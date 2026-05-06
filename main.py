import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from bakong_khqr import KHQR

load_dotenv()


def main() -> None:
    token = os.getenv("BAKONG_TOKEN")
    if not token:
        raise ValueError("BAKONG_TOKEN is not set in the environment variables.")

    khqr = KHQR(token)

    qr = khqr.create_qr(
        bank_account="davit_choun@aclb",
        merchant_name="Ditway",
        merchant_city="Phnom Penh",
        amount=0.01,
        currency="USD",
        store_label="Phsar Thmei",
        phone_number="012345678",
        bill_number="TRX012345",
        terminal_label="POS-01",
        static=False,
        expiration=2,
    )

    project_root = Path(__file__).resolve().parent
    media_dir = project_root / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = media_dir / f"khqr_{stamp}.png"

    image_path = khqr.qr_image(qr, format="png", output_path=str(out_path))

    deeplink = khqr.generate_deeplink(qr, callback="https://bakong.nbc.org.kh", appIconUrl="https://bakong.nbc.gov.kh/images/logo.svg", appName="MyAppName")
    md5 = khqr.generate_md5(qr)
    # Check transaction paid or unpaid
    payment_status = khqr.check_payment(md5)

    # Retrieve the payment information
    payment_info = khqr.get_payment(md5)

    print("QR Code Data:", qr)
    print("Image saved:", image_path)
    print("Deeplink:", deeplink)
    print("Hash MD5:", md5)
    print("Check Payment Status:", payment_status)
    print("Payment Information:", payment_info)


if __name__ == "__main__":
    main()
