import io
from typing import Any

from PIL import Image
from qrcode.image.base import BaseImage


def show_qr_cli(qrcode_object: Any) -> None:
    """Render the QR code in the terminal."""
    qrcode_object.print_ascii(tty=True)


def show_qr_window(
    qr_image: BaseImage,
    size: int = 400,
) -> None:
    """Display the QR code image using Pillow."""
    image_buffer = io.BytesIO()
    qr_image.save(image_buffer)
    image_buffer.seek(0)
    with Image.open(image_buffer) as img:
        resized = img.resize((size, size))
        resized.show(title='QRCode')
