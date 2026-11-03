from typing import Optional, Union, Type
from requests import request, Request
from googlemaps import Client as GoogleMapClient


from django.conf import settings
from django.utils import timezone
from django.db import transaction

from interfaces.general.location import LocationInterface
from utils.helpers.logs import logger
from utils.helpers.exception import CustomException

from apps.auths.models import User
from apps.wallet.models import (
    Transaction, FinancialAsset
)
from apps.wallet.services import WalletService
from apps.wallet.constants import (
    FX, LOCAL, BANK_TRANSFER, CARD, CASH, IN_PROGRESS
)




class GeoapifyService(LocationInterface):
    """all things related to geoapify platform"""
    BASE_URL = settings.GEOAPIFY_BASE_URL
    API_KEY = settings.GEOAPIFY_API_KEY

    @classmethod
    def _initiate_request(
        cls, endpoint: str, params: Optional[dict] = None,
        payload: Optional[dict] = None, method: Optional[str] = "GET",
        extra_headers = None
    ) -> Optional[dict]:
        """request initiator"""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        if method == "GET":
            response = request(
                method=method,
                url=f"{cls.BASE_URL}{endpoint}",
                params=params,
                headers=headers,
                timeout=10
            )
        else:
            response = request(
                method=method,
                url=f"{cls.BASE_URL}{endpoint}",
                json=payload,
                headers=headers,
                timeout=10
            )
        response = cls._parse_response(response)
        return response

    @classmethod
    def _parse_response(
        cls, response: Request
    ) -> Optional[dict]:
        _response = {}
        try:
            _response = response.json()
        except Exception as e:
            logger.exception(f"Error parsing response: {e}")
        return _response

    @classmethod
    def get_coordinate(cls, address: str, country_code: Optional[str] = "ng") -> dict:
        """address to coordinates"""
        endpoint = "/geocode/search"
        params = {
            "format": "json",
            "text": address,
            "filter": country_code,
            "lan": "en",
            "type": "street",
            "limit": 1,
            "apiKey": cls.API_KEY
        }
        try:
            response = cls._initiate_request(endpoint, params=params)
        except Exception as e:
            logger.exception(f"Error fetching coordinates: {e}")
            return {}
        data = response.get("results", [])
        first_street = data[0] if data else {}
        logger.info(f"Geoapify response: {response}\n\nFirst street data: {first_street}")
        coordinates = {
            "latitude": first_street.get("lat", 0.0),
            "longitude": first_street.get("lon", 0.0)
        }
        return coordinates

    @classmethod
    def get_routes(
        cls, start_coord: dict, end_coord: Optional[dict] = None,
        business: Optional[Type["Business"]] = None, mode: Optional[str] = "walk"
    ) -> dict:
        """
        gets routes between two coordinates.
        ideally, this gets the routes between the current user location and a business location.
        """
        endpoint = "/routing"
        if not (end_coord.get("longitude") and end_coord.get("latitude")) and not business:
            raise CustomException(
                message="Either end coordinates or business must be provided.",
            )
        if not end_coord.get("longitude") or not end_coord.get("latitude"):
            end_coord = {
                "latitude": business.geo_location.y,
                "longitude": business.geo_location.x
            }
        params = {
            "apiKey": cls.API_KEY,
            "mode": mode,
            "waypoints": f"{start_coord['latitude']},{start_coord['longitude']}|{end_coord['latitude']},{end_coord['longitude']}",
        }
        try:
            response = cls._initiate_request(endpoint, params=params)
        except Exception as e:
            logger.exception(f"Error fetching routes: {e}")
            response = {}
        return response


class OpenCageService(LocationInterface):
    """all things related to opencage platform"""
    # BASE_URL = settings.OPENCAGE_BASE_URL
    # API_KEY = settings.OPENCAGE_API_KEY

    @classmethod
    def get_coordinate(cls, address: str, country_code: Optional[str] = "ng") -> dict:
        """address to coordinates"""
        # endpoint = "/geocode/v1/json"
        # params = {
        #     "q": address,
        #     "key": cls.API_KEY,
        #     "countrycode": country_code,
        #     "limit": 1
        # }
        # response = cls._initiate_request(endpoint, params=params)
        # logger.info(f"OpenCage response: {response}")
        # return response

class GoogleMapServices(LocationInterface):

    @classmethod
    def get_coordinate(cls, address: str, country_code: Optional[str] = "ng") -> dict:
        """gets the coordinate of an address"""
        client = GoogleMapClient(key=settings.GOOGLE_API_KEY)
        results = client.geocode(address, components={"country": country_code})
        geometry = results[0].get("geometry", {}) if results else {}
        location = geometry.get("location", {})
        return {
            "latitude": location.get("lat", 0.0),
            "longitude": location.get("lng", 0.0)
        }


    @classmethod
    def get_routes(cls, start_coord, end_coord = None, business = None, mode = "walk"):...



class ClientService:

    @classmethod
    def initiate_transaction(
        cls, client: User, data: Union[dict, Type["InitiateTransactionInputType"]]
    ) -> Transaction:
        """initiates a transaction interest by a client to a vendor"""
        from utils.wallet_utils.transactions import TransactionUtil
        from utils.notifications.notifications import NotificationUtil
        from background_tasks.core.tasks import BusinessAsyncOperations


        [
            asset_id, vendor_id, trxn_type
        ] = (
            data.get("asset_id"),
            data.get("vendor_id"),
            data.get("txn_type", "")
        )

        if not isinstance(trxn_type, str):
            trxn_type = trxn_type.value.upper()
        if trxn_type.upper() != FX:
            fin_asset = WalletService.get_financial_asset(
                raise_exc=True, id=asset_id, business__id=vendor_id
            )
            txn_data: dict = cls._validate_txn_data(
                data, client, fin_asset
            )
        else:
            txn_data = cls._validate_fx_trxn_data(
                client, data
            )
        txn = TransactionUtil.create_transaction(**txn_data)
        BusinessAsyncOperations.notify_vendor_about_transaction.delay(txn_id=txn.id)
        schedule_time = txn.date_created + timezone.timedelta(seconds=30)
        BusinessAsyncOperations.check_vendor_transaction_responsiveness.apply_async(
            eta=schedule_time,
            kwargs={"trxn_id": txn.id}
        )
        return txn


    @classmethod
    def _validate_fx_trxn_data(
        cls, client: User, data: dict
    ) -> dict:
        """
        validates all transaction data for foreign exchange trxn
        """
        from apps.wallet.schema.types.wallet import TransferModeEnum
        from utils.wallet_utils.transactions import TransactionUtil

        amount_tendered = data.get("amount_to_withdraw", 0.0)
        source_currency = data.get("source_currency_code")
        destination_currency = data.get("destination_currency_code")
        assert (
            source_currency and destination_currency
        ), "Source and destination currencies must be provided for FX transactions!"
        destination_currency_equiv = TransactionUtil.currency_service\
                    .convert_tendered_amount_to_dest_curr(
                        amount_tendered, source_currency,
                        destination_currency
                    )
        transfer_mode = data.get("transfer_mode", TransferModeEnum.BANK_TRANSFER)
        if not amount_tendered or float(amount_tendered) <= 0:
            raise CustomException(
                message=f"please specify an amount greater than {amount_tendered}"
            )
        if not isinstance(transfer_mode, str):
            transfer_mode = transfer_mode.value

        if transfer_mode.strip().upper() not in [BANK_TRANSFER, CARD, CASH]:
            raise CustomException(
                message=f"Invalid transfer mode {transfer_mode} for foreign exchange transaction."
            )
        trxn_data = {
            "txn_ref": TransactionUtil.generate_txn_reference(),
            "client": client,
            "vendor": None,
            "asset": None,
            "amount": destination_currency_equiv,
            "charge": 0.0,
            "currency": destination_currency or "USD",
            "business": None,
            "collection_mode": data.get("collection_mode").value,
            "transfer_mode": data.get("transfer_mode").value,
            "meta": {
                "client_current_coordinates": {
                    "longitude": data.get("client_current_coordinates").x,
                    "latitude": data.get("client_current_coordinates").y
                },
                "txn_type": FX,
                "currency_pair": {
                    "source_currency_code": source_currency,
                    "destination_currency_code": destination_currency,
                    "source_currency_amount": amount_tendered,
                    "destination_currency_amount": destination_currency_equiv
                }
            },
            "txn_type": FX
        }
        return trxn_data


    @classmethod
    def _validate_withdrawal_amount_against_vendor_liquidity(
        cls, amount_to_withdraw: float, business
    ) -> bool:
        """
        checks if vendor has the amount demanded in the first place
        """
        business_current_liquidity = business.available_liquidity
        if float(amount_to_withdraw) > float(business_current_liquidity):
            return False
        return True


    @classmethod
    def _validate_withdrawal_amount_against_asset_range(
        cls, asset, amount_to_withdraw: float
    ) -> bool:
        """
        validates that the amount to withdraw is
        within the range of the financial asset.
        """
        if "+" in asset.range:
            _range = asset.range
            amount = float(str(_range).replace("+", ""))
            if amount_to_withdraw < amount:
                return False
            return True
        min_amount, max_amount = asset.range.split("-")
        min_amount, max_amount = float(min_amount), float(max_amount)
        if not (min_amount <= amount_to_withdraw <= max_amount):
            return False
        return True

    @classmethod
    def prepare_client_txn_data(
        cls, client: User, data: Union[dict, Type["InitiateTransactionInputType"]],
        asset: FinancialAsset, **kwargs
    ) -> dict:
        """prepares a dict of data to create a transaction"""
        from utils.wallet_utils.transactions import TransactionUtil

        txn_ref = TransactionUtil.generate_txn_reference()
        business_type = asset.business.business_type or "LOCAL"
        txn_data = {
            "txn_ref": txn_ref,
            "client": client,
            "vendor": (asset.business and asset.business.owner) or None,
            "asset": asset,
            "amount": data.get("amount_to_withdraw"),
            "charge": asset.charge_rate,
            "currency": asset.currency_code,
            "business": asset.business,
            "collection_mode": data.get("collection_mode").value,
            "transfer_mode": data.get("transfer_mode").value,
            "txn_type": business_type, #transaction type is automatically the type of business patronized.
            "extra_charge": kwargs.get("extra_charge", {}),
            "txn_location": data.get("collection_location"),
            "description": f"Withdrawal transaction initiated by {client.email}.",
            "category": "client_cash_withdrawal",
            "meta": {
                "client_current_location": {
                    "longitude": data.get("client_current_coordinates").x,
                    "latitude": data.get("client_current_coordinates").y
                },
                "currency_pair": {
                    "source_currency_code": asset.currency_code,
                    "destination_currency_code": asset.currency_code
                }
            }
        }
        return txn_data

    @classmethod
    def _validate_txn_data(
        cls, data: Union[dict, Union[dict, Type["InitiateTransactionInputType"]]],
        client: User, asset: FinancialAsset
    ) -> Optional[dict]:
        """validates all transaction data"""
        from utils.core_utils.business_utils import BusinessUtil
        from apps.core.constants import MEET_UP

        txn_policy = BusinessUtil.fetch_business_txn_policy_for_current_client(
            client, asset.business.id
        )
        amount_to_withdraw: float = data.get("amount_to_withdraw") or 0.0
        cash_collection_mode = data.get("collection_mode").value
        extra_charge = 0.0
        if not amount_to_withdraw or float(amount_to_withdraw) <= 0:
            raise CustomException(
                message=f"please specify an amount greater than {amount_to_withdraw}"
            )
        if not cls._validate_withdrawal_amount_against_vendor_liquidity(
                amount_to_withdraw, asset.business
            ):
            raise CustomException(
                message=(
                    f"amount to withdraw: {amount_to_withdraw} currently exceeds vendor's available liquidity: "
                    f"{asset.business.available_liquidity}\n"
                    "Try Checking another vendor that has up to the amount you need!"
                )
            )
        if not cls._validate_withdrawal_amount_against_asset_range(asset, amount_to_withdraw):
            raise CustomException(
                message=f"Amount to withdraw {amount_to_withdraw} is not within the range of the selected asset: {asset.range}."
            )
        if txn_policy and cash_collection_mode not in txn_policy.cash_collection_mode:
            raise CustomException(
                message=f"This vendor doesn't support the chosen collection mode {cash_collection_mode}."
            )
        if cash_collection_mode == MEET_UP:
            extra_charge = (txn_policy and txn_policy.meet_up_charge) or 0.0
        extra_charge_data = {
            "amount": extra_charge,
            "reason": "meet up charge"
        } if extra_charge > 0 else {}
        return cls.prepare_client_txn_data(
            client, data, asset, extra_charge=extra_charge_data
        )


    @classmethod
    def accept_proposed_fx_rate(
        cls, client: User, trxn_id: str, rate: float,
        business_id: int | str
    ) -> Transaction:
        """
        from the list of proposed rates by fx vendors,
        this methods allows the client accept a rate.
        """
        from utils.wallet_utils.transactions import TransactionUtil
        from utils.core_utils.business_utils import BusinessUtil
        from background_tasks.core.tasks import BusinessAsyncOperations

        trxn = TransactionUtil.get_transaction(id=trxn_id)
        if not trxn:
            raise CustomException(
                message="Invalid Transaction ID given!"
            )
        vendor_who_proposed_rate = BusinessUtil.get_business({"id": business_id})
        valid, exception_msg = cls._validate_fx_proposal_acceptance_data(
                    client, trxn_id, rate, business_id,
                    trxn, vendor_who_proposed_rate
                )
        if not valid:
            raise CustomException(
                message=exception_msg
            )
        with transaction.atomic():
            trxn.charge = rate
            trxn.business = vendor_who_proposed_rate
            trxn.vendor = vendor_who_proposed_rate.owner
            trxn.status = IN_PROGRESS
            trxn.save()
        transaction.on_commit(
            lambda : cls.post_rate_acceptance_callback(
                trxn, rate
            )
        )
        return trxn

    @classmethod
    def _validate_fx_proposal_acceptance_data(
        cls, client: User, trxn_id: int | str,
        rate: float, business_id: int | str,
        trxn: Transaction | None = None,
        business_who_proposed = None
    ) -> tuple[bool, str]:
        """
        validates data for fx transaction proposal
        acceptance
        """
        if not trxn:
            message = f"Transaction with ID {trxn_id} not found."
            return False, message
        if trxn.client.id != client.id:
            message = "You are not authorized to accept the FX rate for this transaction."
            return False, message
        if not rate or float(rate) <= 0:
            message = "Please specify a valid FX rate greater than {}"
        if not business_who_proposed:
            message = f"Cannot find vendor with the given ID: {business_id}"
            return False, message
        return True, ""


    @classmethod
    def _update_trxn_amount_with_accepted_rate(
        cls, trxn: Transaction, accepted_rate: float | int | None = 0,
        ignore_save: bool = False
    ) -> Transaction:
        """
        updates transaction amount based on the rate
        accepted from a proposing vendor
        """
        currency_pair = trxn.meta.get("currency_pair", {})
        source_amount = currency_pair.get("source_currency_amount")
        accepted_rate = accepted_rate or trxn.charge
        if source_amount:
            trxn.amount = round(float(
                source_amount / accepted_rate
            ), settings.DECIMAL_PLACES)
        if not ignore_save:
            trxn.save(update_fields=["amount"])
        return trxn

    @classmethod
    def post_rate_acceptance_callback(
        cls, trxn: Transaction, rate: float | int | None = 0
    ) -> bool:
        """
        performs needed post acceptance tasks
        """
        from background_tasks.core.tasks import BusinessAsyncOperations

        cls._update_trxn_amount_with_accepted_rate(trxn, rate)
        BusinessAsyncOperations\
                .notify_proposing_vendor_of_acceptance\
                .delay(
                    trxn_id=trxn.id
                )
        return True
