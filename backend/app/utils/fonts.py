"""
Thai font registration utility for PDF generation.

Searches for Thai-compatible fonts on the system and registers them
with reportlab for proper Thai text rendering in PDF exports.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Directory for cached downloaded fonts
FONTS_DIR = Path(__file__).parent.parent.parent / "fonts"

# Thai font search paths organized by variant
THAI_FONT_SEARCH_PATHS = {
    "regular": [
        # Local project fonts (downloaded cache)
        FONTS_DIR / "Sarabun-Regular.ttf",
        FONTS_DIR / "NotoSansThai-Regular.ttf",
        # macOS system fonts
        Path("/System/Library/Fonts/Supplemental/THSarabun.ttf"),
        # Linux system fonts
        Path("/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"),
        Path("/usr/share/fonts/truetype/thai/Sarabun-Regular.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansThai-Regular.ttf"),
        # Windows
        Path("C:/Windows/Fonts/tahoma.ttf"),  # Tahoma has basic Thai support
    ],
    "bold": [
        FONTS_DIR / "Sarabun-Bold.ttf",
        FONTS_DIR / "NotoSansThai-Bold.ttf",
        Path("/System/Library/Fonts/Supplemental/THSarabun Bold.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf"),
        Path("/usr/share/fonts/truetype/thai/Sarabun-Bold.ttf"),
        Path("C:/Windows/Fonts/tahomabd.ttf"),
    ],
    "italic": [
        FONTS_DIR / "Sarabun-Italic.ttf",
        FONTS_DIR / "NotoSansThai-Regular.ttf",  # fallback
        Path("/System/Library/Fonts/Supplemental/THSarabun Italic.ttf"),
        Path("/usr/share/fonts/truetype/thai/Sarabun-Italic.ttf"),
    ],
    "bold_italic": [
        FONTS_DIR / "Sarabun-BoldItalic.ttf",
        FONTS_DIR / "NotoSansThai-Bold.ttf",  # fallback
        Path("/System/Library/Fonts/Supplemental/THSarabun Bold Italic.ttf"),
        Path("/usr/share/fonts/truetype/thai/Sarabun-BoldItalic.ttf"),
    ],
}

# Sarabun font download URLs from Google Fonts GitHub repository
SARABUN_DOWNLOAD_URLS = {
    "Sarabun-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/sarabun/Sarabun-Regular.ttf",
    "Sarabun-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/sarabun/Sarabun-Bold.ttf",
    "Sarabun-Italic.ttf": "https://github.com/google/fonts/raw/main/ofl/sarabun/Sarabun-Italic.ttf",
    "Sarabun-BoldItalic.ttf": "https://github.com/google/fonts/raw/main/ofl/sarabun/Sarabun-BoldItalic.ttf",
}

_thai_font_registered = False


def _find_font(variant: str = "regular") -> Path | None:
    """Find a Thai font file on the system for the given variant."""
    for path in THAI_FONT_SEARCH_PATHS.get(variant, []):
        if path.exists():
            return path
    return None


def _download_font(filename: str, url: str) -> Path | None:
    """Download a font file from URL and cache it locally."""
    import urllib.request
    import urllib.error

    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    target = FONTS_DIR / filename

    if target.exists():
        return target

    try:
        logger.info(f"Downloading Thai font: {filename}...")
        urllib.request.urlretrieve(url, str(target))
        logger.info(f"Successfully downloaded: {filename}")
        return target
    except (urllib.error.URLError, OSError) as e:
        logger.warning(f"Failed to download font {filename}: {e}")
        # Clean up partial download
        if target.exists():
            target.unlink()
        return None


def _download_sarabun_fonts() -> bool:
    """Download Sarabun fonts from Google Fonts if not available locally."""
    downloaded = False
    for filename, url in SARABUN_DOWNLOAD_URLS.items():
        target = FONTS_DIR / filename
        if target.exists():
            downloaded = True
            continue
        result = _download_font(filename, url)
        if result:
            downloaded = True
    return downloaded


def register_thai_fonts() -> bool:
    """
    Register Thai fonts with reportlab for PDF generation.

    Searches for Thai fonts on the system first. If not found,
    attempts to download Sarabun fonts from Google Fonts.

    Returns True if Thai fonts are available and registered.
    """
    global _thai_font_registered

    if _thai_font_registered:
        return True

    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        logger.warning("reportlab not installed, cannot register Thai fonts")
        return False

    # Try to find regular font on system first
    regular = _find_font("regular")

    # If no system font found, try downloading Sarabun
    if not regular:
        logger.info("No Thai font found on system, attempting to download Sarabun fonts...")
        _download_sarabun_fonts()
        regular = _find_font("regular")

    if not regular:
        logger.warning(
            "No Thai font found. PDF export may not render Thai text correctly. "
            "Install Thai fonts or ensure internet access for automatic download."
        )
        return False

    try:
        # Register regular font
        pdfmetrics.registerFont(TTFont("ThaiFont", str(regular)))
        logger.info(f"Registered Thai font: {regular}")

        # Register bold variant
        bold = _find_font("bold")
        if bold:
            pdfmetrics.registerFont(TTFont("ThaiFont-Bold", str(bold)))
        else:
            pdfmetrics.registerFont(TTFont("ThaiFont-Bold", str(regular)))

        # Register italic variant
        italic = _find_font("italic")
        if italic:
            pdfmetrics.registerFont(TTFont("ThaiFont-Italic", str(italic)))
        else:
            pdfmetrics.registerFont(TTFont("ThaiFont-Italic", str(regular)))

        # Register bold-italic variant
        bold_italic = _find_font("bold_italic")
        if bold_italic:
            pdfmetrics.registerFont(TTFont("ThaiFont-BoldItalic", str(bold_italic)))
        else:
            pdfmetrics.registerFont(TTFont("ThaiFont-BoldItalic", str(regular)))

        # Register font family for automatic bold/italic mapping
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily(
            "ThaiFont",
            normal="ThaiFont",
            bold="ThaiFont-Bold",
            italic="ThaiFont-Italic",
            boldItalic="ThaiFont-BoldItalic",
        )

        _thai_font_registered = True
        logger.info("Thai fonts registered successfully for PDF generation")
        return True

    except Exception as e:
        logger.error(f"Failed to register Thai fonts: {e}")
        return False
