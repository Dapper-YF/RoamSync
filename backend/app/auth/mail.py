import smtplib
import ssl
from email.message import EmailMessage

from anyio import CapacityLimiter, to_thread

from app.auth.config import AuthConfig


class AccountMail:
    def __init__(self, config: AuthConfig):
        if config.mail is None:
            raise RuntimeError("Production accounts require mail delivery.")
        self.preferences = config.mail
        self.reset_url = f"{config.origin}{config.base_path}/password/reset"
        self.limiter = CapacityLimiter(4)

    def send(self, recipient: str, subject: str, body: str):
        preferences = self.preferences
        message = EmailMessage()
        message["From"] = preferences.sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP_SSL(preferences.host, preferences.port, timeout=8, context=ssl.create_default_context()) as delivery:
            delivery.login(preferences.user, preferences.password)
            delivery.send_message(message)

    async def registration(self, kind: str, recipient: str, code: str):
        await to_thread.run_sync(self.send, recipient, "RoamSync 注册验证码",
                                 f"你的 RoamSync 注册验证码为 {code}，十分钟内有效。", limiter=self.limiter)

    async def reset(self, kind: str, recipient: str, token: str):
        await to_thread.run_sync(
            self.send, recipient, "RoamSync 密码重置",
            f"你可以在 {self.reset_url} 输入以下一次性重置凭据。十分钟内有效。\n\n{token}",
            limiter=self.limiter,
        )
