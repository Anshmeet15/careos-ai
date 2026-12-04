"""Local provider simulation. Live delivery remains disabled until a provider is configured."""


class LocalMessageAdapter:
    status = "simulated"

    def deliver(self, *, channel, request_id):
        # The test adapter accepts metadata only. It never receives network credentials or destinations.
        return {"status": self.status, "reference": f"LOCAL-{request_id}"}


PROVIDERS = {channel: LocalMessageAdapter() for channel in ("sms", "email", "whatsapp")}
