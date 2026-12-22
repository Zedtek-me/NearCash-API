import firebase_admin
from firebase_admin import credentials
from firebase_admin import messaging

from django.conf import settings

from utils.helpers.logs import logger


class FirebaseService:
    """all things firebase"""
    def __init__(self):
        self.cred = credentials.Certificate(
            f"{settings.BASE_DIR}"
            f"/{settings.FIREBASE_CREDENTIAL_FILE}"
        )
        try:
            self.app = firebase_admin.get_app()
        except Exception as e:
            logger.exception(e)
            logger.debug("initializing new fcm app...")
            self.app = firebase_admin.initialize_app(self.cred)


    def send_push_msg(
        self, data: dict | None = None, recipient_fids: list | None = None,
        **kwargs
    ) -> bool:
        """
        sends push notification to the given recipients' platform
        """
        recipient_fids = recipient_fids or kwargs.get("recipient_fids", [])
        message_data = data or kwargs.get("data", {})
        is_notification = kwargs.get("is_notification")
        if not recipient_fids:
            return False

        if is_notification:
            assert (
                "title" in message_data and "body" in message_data
            ), "Notification message must contain a title and a body!"
            message_data = self._get_notification_instance(
                message_data,
            )
            fcm_message = messaging.MulticastMessage(
                fids=recipient_fids,
                notification=message_data,
                android=messaging.AndroidConfig(
                    notification=messaging.AndroidNotification(
                        default_sound=True
                    )
                ),
                apns=messaging.APNSConfig(
                    payload=messaging.APNSPayload(
                        aps=messaging.Aps(sound="default")
                    )
                ),
            )
        else:
            fcm_message = messaging.MulticastMessage(
                data=message_data,
                fids=recipient_fids
            )
        response = messaging.send_each_for_multicast(fcm_message)
        failed_responses = []
        if response.failure_count > 0:
            responses = response.responses
            for idx, resp in enumerate(responses):
                if not resp.success:
                    failed_responses.append(recipient_fids[idx])
            logger.debug(f"failed to send notification to the given fids:: {failed_responses}")
            # TODO: log failed fids somewhere, alongside the message data they were meant to receive.
            # if the message isn't really a time-sensitive type, implement a background check for a retry or something related.
            return False
        logger.debug(
            f"response: {response}\n"
            f"responses:: {response.responses}"
        )
        return True


    def _get_notification_instance(
        self, notification_msg: dict
    ) -> messaging.Notification:
        """
        constructs an FCM notification from the given message
        """
        notification = messaging.Notification(
            title=notification_msg.get("title"),
            body=notification_msg.get("body")
        )
        return notification
