"""Read text and barcodes from a picture of a document, entirely on this machine."""
from .documents import DocumentError


def _open(path):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise DocumentError("scanning needs: pip install 'offline-persona[scan]'") from None
    return ImageOps.exif_transpose(Image.open(path)).convert("L")


def read_text(path, mrz: bool = False) -> str:
    image = _open(path)
    import pytesseract

    config = "--psm 6"
    if mrz:
        config += " -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
    return pytesseract.image_to_string(image, config=config)


def read_barcode(path) -> str:
    image = _open(path)
    import zxingcpp

    for code in zxingcpp.read_barcodes(image):
        if code.format == zxingcpp.BarcodeFormat.PDF417:
            return code.bytes.decode("latin-1")
    raise DocumentError("no barcode found in the picture")
