# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Images of a report: uploaded files, fields and the logo of the company."""

import base64
import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from odoo.exceptions import UserError
from odoo.tools.image import EXIF_TAG_ORIENTATION, image_process

PIXELS_PER_POINT = 200 / 72  # enough to print
MIMETYPES = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'GIF': 'image/gif', 'WEBP': 'image/webp'}


@dataclass(slots=True, frozen=True)
class ReportImage:
    key: str
    content: bytes
    mimetype: str
    width: int
    height: int

    @property
    def data_uri(self):
        return f'data:{self.mimetype};base64,{base64.b64encode(self.content).decode()}'

    def fit(self, width, height):
        """ Return the largest size with the proportions of the image that fits in a box. """
        scale = min(width / self.width, height / self.height)
        return self.width * scale, self.height * scale


def make_image(content, width, height):
    """ Return the image reduced to what is needed to print it in a box, in points.

    :return: ``None`` if it cannot be printed, as with the vector images
    """
    if not content:
        return None
    size = tuple(max(1, round(length * PIXELS_PER_POINT)) for length in (width, height))
    try:
        content = bytes(image_process(content, size=size))
        with Image.open(io.BytesIO(content)) as image:
            mimetype = MIMETYPES.get(image.format)
            if image.getexif().get(EXIF_TAG_ORIENTATION, 1) != 1:
                # Small images keep it, and the PDF would ignore it
                output = io.BytesIO()
                image_format = image.format
                image = ImageOps.exif_transpose(image)  # noqa: PLW2901
                image.save(output, image_format, quality=95)
                content = output.getvalue()
            image_width, image_height = image.size
    except (UserError, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        return None
    if not mimetype:
        return None
    return ReportImage(hashlib.sha1(content).hexdigest(), content, mimetype, image_width, image_height)
