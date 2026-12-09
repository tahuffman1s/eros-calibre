# eros e-reader: calibre device driver plugin.
#
# Copyright (C) 2026 the eros authors
# License: GPL-3.0-or-later (calibre is GPL-3.0; this plugin is loaded into it and uses its
# classes, so it is distributed under the same license). See https://www.gnu.org/licenses/.
#
# The eros e-reader's USB drive mode (docs/usb-drive.md) shows the data partition (the books
# are in its root) and the SD card as two USB mass-storage drives. This plugin makes calibre
# treat them as one device: the internal drive is "main memory", the SD card is "card A".
#
# What the device (gadget) must present, and what this plugin matches on:
#   idVendor 0x1d6b, idProduct 0x0104   (Linux Foundation, multifunction composite gadget)
#   bcdDevice 0x0200                    (BCD below; 0x0100 is taken by calibre's Bookeen Diva HD
#                                        driver, which also claims 1d6b:0104)
#   manufacturer string "eros", product string "eros e-reader"   (checked in can_handle, so
#                                        another 1d6b:0104 gadget is not grabbed)
#   SCSI inquiry vendor "eros", product "e-reader"; LUN 0 = internal storage, LUN 1 = SD card
#   (calibre tells main memory and card apart by LUN order, not by these names).
#
# On the drives calibre keeps its usual files at the drive root: metadata.calibre (JSON list,
# one entry per book with lpath, title, authors, series, tags, device_collections, uuid) and
# driveinfo.calibre. Books go in the drive root or in folders below it. For every book calibre
# sends, this plugin also writes its cover next to it under the same name ("Title - Author.epub"
# with "Title - Author.jpg"); Rosie reads that. The thumbnail entries are dropped from
# metadata.calibre when it is written, so the file stays small.

import os

from calibre.devices.usbms.driver import USBMS

try:
    from calibre import fsync
except ImportError:  # very old calibre

    def fsync(f):
        f.flush()
        os.fsync(f.fileno())


class EROS(USBMS):
    name = 'eros e-reader'
    gui_name = 'eros e-reader'
    description = 'Communicate with the eros e-reader in its USB drive mode (internal storage and SD card)'
    author = 'eros'
    supported_platforms = ['windows', 'osx', 'linux']
    version = (1, 0, 0)
    minimum_calibre_version = (5, 0, 0)

    # What Rosie opens, preferred first (calibre sends the first of these the book has).
    FORMATS = ['epub', 'pdf', 'djvu', 'fb2', 'mobi', 'azw3', 'azw', 'cbz', 'cbr', 'txt', 'rtf', 'docx', 'odt', 'html']

    VENDOR_ID = [0x1D6B]
    PRODUCT_ID = [0x0104]
    BCD = [0x0200]

    # The strings the device reports (USB descriptors); see can_handle().
    USB_MANUFACTURER = 'eros'
    USB_PRODUCT = 'eros e-reader'

    # SCSI inquiry vendor "eros", product "e-reader". calibre upper-cases what it compares on
    # Windows, so these are upper case.
    VENDOR_NAME = 'EROS'
    WINDOWS_MAIN_MEM = WINDOWS_CARD_A_MEM = 'E-READER'
    MAIN_MEMORY_VOLUME_LABEL = 'eros e-reader'
    STORAGE_CARD_VOLUME_LABEL = 'eros e-reader card'

    # Books in the root of the drive, folders allowed.
    EBOOK_DIR_MAIN = ''
    EBOOK_DIR_CARD_A = ''
    SUPPORTS_SUB_DIRS = True

    # The cover goes next to the book as <name>.jpg; remove it with the book. 540 px high is
    # the size of Rosie's largest cover (calibre fits the cover inside a square of this size).
    THUMBNAIL_HEIGHT = 540
    THUMBNAIL_COMPRESSION_QUALITY = 70
    DELETE_EXTS = ['.jpg', '.jpeg', '.png']

    @classmethod
    def can_handle(cls, device_info, debug=False):
        # device_info: (vendor id, product id, bcd, manufacturer, product, serial number).
        # Where the platform gave no strings (empty), the IDs and bcdDevice decide.
        manufacturer, product = device_info[3], device_info[4]
        if manufacturer and manufacturer.strip() != cls.USB_MANUFACTURER:
            return False
        if product and product.strip() != cls.USB_PRODUCT:
            return False
        return True

    def is_allowed_book_file(self, filename, path, prefix):
        # Skip hidden folders and files (".thumbnails", ".covers", the wireless state file).
        rel = os.path.join(path, filename).partition(self.normalize_path(prefix))[2]
        return not any(part.startswith('.') for part in rel.replace('\\', '/').split('/') if part)

    def upload_cover(self, path, filename, metadata, filepath):
        coverdata = getattr(metadata, 'thumbnail', None)
        if coverdata and coverdata[2]:
            with open(os.path.join(path, filename) + '.jpg', 'wb') as f:
                f.write(coverdata[2])
                fsync(f)

    def sync_booklists(self, booklists, end_session=True):
        # The cover is a file next to the book. Keeping a base64 thumbnail of every book in
        # metadata.calibre as well would make that file tens of megabytes for a big library.
        for blist in booklists:
            for book in blist or ():
                try:
                    book.thumbnail = None
                except Exception:
                    pass
        USBMS.sync_booklists(self, booklists, end_session=end_session)
