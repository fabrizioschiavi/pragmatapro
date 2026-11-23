#!/usr/bin/env python3
"""
Generate a Unicode coverage file for OpenType fonts.

This script analyzes one or more font files and produces a formatted text
document showing Unicode character coverage organized by Unicode blocks.

With --recursive, it scans a folder (and all subfolders) for .ttf/.otf files
and writes one .txt file and one .rtf file per font into an output folder,
mirroring the subfolder structure of the input folder. The .rtf file uses
the analyzed font itself (it must be installed to show the real glyphs).

example usage recursively:
python generate_font_coverage.py -r Desktop/fonts -o Desktop/coverages

"""

import argparse
import contextlib
import io
import math
import sys
import unicodedata
from pathlib import Path
from fontTools.ttLib import TTFont

POSITION_HEADER_NARROW = "Position 0 1 2 3 4 5 6 7 8 9 A B C D E F"
POSITION_HEADER_WIDE = (
    "Position 0  1  2  3  4  5  6  7  8  9  A  B  C  D  E  F"
)
PREFIX_SPACE = " "
SUFFIX_SPACE = " "


def eprintf(*args, **kwargs):
    """Print to stderr."""
    print(*args, file=sys.stderr, **kwargs)


def write(s):
    """Write to stdout without newline."""
    sys.stdout.write(s)


def is_combining(cp):
    """Check if a codepoint is a combining character."""
    return unicodedata.category(chr(cp)) in ("Mn", "Mc", "Me")


def is_printable(cp):
    """Check if a codepoint is printable (not a control or format character)."""
    return (
        (not (0x2060 <= cp <= 0x206F))
        and not (unicodedata.category(chr(cp)) in ("Cc", "Cf", "Zs"))
    )


UNICODE_BLOCKS = [
    (0x0000, 0x007F, "Basic Latin"),
    (0x0080, 0x00FF, "Latin-1 Supplement"),
    (0x0100, 0x017F, "Latin Extended-A"),
    (0x0180, 0x024F, "Latin Extended-B"),
    (0x0250, 0x02AF, "IPA Extensions"),
    (0x02B0, 0x02FF, "Spacing Modifier Letters"),
    (0x0300, 0x036F, "Combining Diacritical Marks"),
    (0x0370, 0x03FF, "Greek and Coptic"),
    (0x0400, 0x04FF, "Cyrillic"),
    (0x0500, 0x052F, "Cyrillic Supplement"),
    (0x0530, 0x058F, "Armenian"),
    (0x0590, 0x05FF, "Hebrew"),
    (0x0600, 0x06FF, "Arabic"),
    (0x0700, 0x074F, "Syriac"),
    (0x0750, 0x077F, "Arabic Supplement"),
    (0x0780, 0x07BF, "Thaana"),
    (0x0900, 0x097F, "Devanagari"),
    (0x0980, 0x09FF, "Bengali"),
    (0x1680, 0x169F, "Ogham"),
    (0x16A0, 0x16FF, "Runic"),
    (0x1700, 0x171F, "Tagalog"),
    (0x1AB0, 0x1AFF, "Combining Diacritical Marks Extended"),
    (0x1B00, 0x1B7F, "Balinese"),
    (0x1D00, 0x1D7F, "Phonetic Extensions"),
    (0x1D80, 0x1DBF, "Phonetic Extensions Supplement"),
    (0x1DC0, 0x1DFF, "Combining Diacritical Marks Supplement"),
    (0x1E00, 0x1EFF, "Latin Extended Additional"),
    (0x1F00, 0x1FFF, "Greek Extended"),
    (0x2000, 0x206F, "General Punctuation"),
    (0x2070, 0x209F, "Superscripts and Subscripts"),
    (0x20A0, 0x20CF, "Currency Symbols"),
    (0x20D0, 0x20FF, "Combining Diacritical Marks for Symbols"),
    (0x2100, 0x214F, "Letterlike Symbols"),
    (0x2150, 0x218F, "Number Forms"),
    (0x2190, 0x21FF, "Arrows"),
    (0x2200, 0x22FF, "Mathematical Operators"),
    (0x2300, 0x23FF, "Miscellaneous Technical"),
    (0x2400, 0x243F, "Control Pictures"),
    (0x2440, 0x245F, "Optical Character Recognition"),
    (0x2460, 0x24FF, "Enclosed Alphanumerics"),
    (0x2500, 0x257F, "Box Drawing"),
    (0x2580, 0x259F, "Block Elements"),
    (0x25A0, 0x25FF, "Geometric Shapes"),
    (0x2600, 0x26FF, "Miscellaneous Symbols"),
    (0x2700, 0x27BF, "Dingbats"),
    (0x27C0, 0x27EF, "Miscellaneous Mathematical Symbols-A"),
    (0x27F0, 0x27FF, "Supplemental Arrows-A"),
    (0x2800, 0x28FF, "Braille Patterns"),
    (0x2900, 0x297F, "Supplemental Arrows-B"),
    (0x2980, 0x29FF, "Miscellaneous Mathematical Symbols-B"),
    (0x2A00, 0x2AFF, "Supplemental Mathematical Operators"),
    (0x2B00, 0x2BFF, "Miscellaneous Symbols and Arrows"),
    (0x2C00, 0x2C5F, "Glagolitic"),
    (0x2C60, 0x2C7F, "Latin Extended-C"),
    (0x2C80, 0x2CFF, "Coptic"),
    (0x2D00, 0x2D2F, "Georgian Supplement"),
    (0x2D30, 0x2D7F, "Tifinagh"),
    (0x2D80, 0x2DDF, "Ethiopic Extended"),
    (0x2DE0, 0x2DFF, "Cyrillic Extended-A"),
    (0x2E00, 0x2E7F, "Supplemental Punctuation"),
    (0xE000, 0xE00A, "Nerd Fonts - Pomicons"),
    (0xE00B, 0xE09F, "Private Use Area"),
    (0xE0A0, 0xE0A3, "Nerd Fonts - Powerline"),
    (0xE0A4, 0xE0AF, "Private Use Area"),
    (0xE0B0, 0xE0D7, "Nerd Fonts - Powerline"),
    (0xE200, 0xE2A9, "Nerd Fonts - Font Awesome Extension"),
    (0xE2AA, 0xE2FF, "Private Use Area"),
    (0xE300, 0xE3E3, "Nerd Fonts - Weather Icons"),
    (0xE5FA, 0xE6B8, "Nerd Fonts - Seti-UI + Custom"),
    (0xE700, 0xE8EF, "Nerd Fonts - Devicons"),
    (0xEA60, 0xEC1E, "Nerd Fonts - Codicons"),
    (0xED00, 0xEDFF, "Nerd Fonts - Font Awesome"),
    (0xEE00, 0xEE0B, "Nerd Fonts - Progress Indicators"),
    (0xEE0C, 0xF2FF, "Nerd Fonts - Font Awesome"),
    (0xF300, 0xF381, "Nerd Fonts - Font Logos"),
    (0xF400, 0xF533, "Nerd Fonts - Octicons"),
    (0xF500, 0xF7FF, "Nerd Fonts - Material Design"),
    (0xF800, 0xF8EF, "Private Use Area"),
    (0xF8F0, 0xFADF, "Nerd Fonts - Material Design (v2 range)"),
    (0xFB00, 0xFB4F, "Alphabetic Presentation Forms"),
    (0xFB50, 0xFDFF, "Arabic Presentation Forms-A"),
    (0xFE00, 0xFE0F, "Variation Selectors"),
    (0xFE10, 0xFE1F, "Vertical Forms"),
    (0xFE20, 0xFE2F, "Combining Half Marks"),
    (0xFE30, 0xFE4F, "CJK Compatibility Forms"),
    (0xFE50, 0xFE6F, "Small Form Variants"),
    (0xFE70, 0xFEFF, "Arabic Presentation Forms-B"),
    (0xFF00, 0xFFEF, "Halfwidth and Fullwidth Forms"),
    (0xFFF0, 0xFFFF, "Specials"),
    (0x10000, 0x1007F, "Linear B Syllabary"),
    (0x10080, 0x100FF, "Linear B Ideograms"),
    (0x10100, 0x1013F, "Aegean Numbers"),
    (0x10140, 0x1018F, "Ancient Greek Numbers"),
    (0x10190, 0x101CF, "Ancient Symbols"),
    (0x101D0, 0x101FF, "Phaistos Disc"),
    (0x10280, 0x1029F, "Lycian"),
    (0x102A0, 0x102DF, "Carian"),
    (0x10300, 0x1032F, "Old Italic"),
    (0x10330, 0x1034F, "Gothic"),
    (0x10380, 0x1039F, "Ugaritic"),
    (0x103A0, 0x103DF, "Old Persian"),
    (0x10400, 0x1044F, "Deseret"),
    (0x10450, 0x1047F, "Shavian"),
    (0x10480, 0x104AF, "Osmanya"),
    (0x10800, 0x1083F, "Cypriot Syllabary"),
    (0x1D400, 0x1D7FF, "Mathematical Alphanumeric Symbols"),
    (0x1F000, 0x1F02F, "Mahjong Tiles"),
    (0x1F030, 0x1F09F, "Domino Tiles"),
    (0x1F0A0, 0x1F0FF, "Playing Cards"),
    (0x1F100, 0x1F1FF, "Enclosed Alphanumeric Supplement"),
    (0x1F200, 0x1F2FF, "Enclosed Ideographic Supplement"),
    (0x1F300, 0x1F5FF, "Miscellaneous Symbols and Pictographs"),
    (0x1F600, 0x1F64F, "Emoticons"),
    (0x1F650, 0x1F67F, "Ornamental Dingbats"),
    (0x1F680, 0x1F6FF, "Transport and Map Symbols"),
    (0x1F700, 0x1F77F, "Alchemical Symbols"),
    (0x1F780, 0x1F7FF, "Geometric Shapes Extended"),
    (0x1F800, 0x1F8FF, "Supplemental Arrows-C"),
    (0x1F900, 0x1F9FF, "Supplemental Symbols and Pictographs"),
    (0x1FA00, 0x1FA6F, "Chess Symbols"),
    (0x1FA70, 0x1FAFF, "Symbols and Pictographs Extended-A"),
    (0x1FB00, 0x1FBFF, "Symbols for Legacy Computing"),
    (0xF0000, 0xF1AF0, "Nerd Fonts - Material Design"),
    (0xF1AF1, 0xFFFFF, "Private Use Area"),
    (0x100000, 0x10FFFF, "Supplementary Private Use Area-B"),
]


def _make_block_finder():
    last_idx = 0

    def find_block_name(cp):
        """Find the Unicode block name for a codepoint."""
        nonlocal last_idx
        num_blocks = len(UNICODE_BLOCKS)
        for offset in range(num_blocks):
            idx = (last_idx + offset) % num_blocks
            start, end, name = UNICODE_BLOCKS[idx]
            if start <= cp <= end:
                last_idx = idx
                return name

    return find_block_name


find_block_name = _make_block_finder()


def calc_wide_blocks(codepoints):
    """Calculate which Unicode blocks should use double-width spacing."""
    wide_blocks = []

    for start, end, name in UNICODE_BLOCKS:
        count_wide = 0

        for cp in codepoints:
            if start <= cp <= end:
                if 0x1F96 <= cp <= 0x1F97 or 0x100104 <= cp <= 0x100107:
                    continue

                advance, lsb, xmax = codepoints[cp]
                width = max(advance, xmax - lsb)

                if width >= 1536:
                    count_wide += 1

        if count_wide > 2:
            wide_blocks.append((start, end))

    return wide_blocks


def in_wide_block(wide_blocks, start, end):
    """Determine if a line should use double-width spacing."""
    for cp in range(start, end):
        for block_start, block_end in wide_blocks:
            if block_start <= cp <= block_end:
                return True
    return False


def calc_prefix_spaces(codepoints, cp):
    """Calculate number of spaces to add before a char."""
    lsb = codepoints[cp][1]
    if lsb < -512:
        return math.ceil(-lsb / 1024)
    return 0


def calc_suffix_spaces(
    combining_base, codepoints, is_wide, cp, prefix_spaces
):
    """Calculate number of spaces to add after a char."""
    advance = codepoints[cp][0]
    if is_combining(cp):
        advance = max(advance, codepoints[ord(combining_base)][0])

    expected_width = 2048 if is_wide else 1024
    shortfall = max(0, expected_width - advance)
    nspaces = math.ceil(shortfall / 1024)
    nspaces -= prefix_spaces

    return nspaces


def write_codepoint(combining_base, codepoints, is_wide, cp):
    """Write a codepoint."""
    char = chr(cp)
    prefix_spaces = 0

    if is_combining(cp):
        write(combining_base)
    elif cp == 0x1F96 or cp == 0x1F97:
        pass
    else:
        prefix_spaces = calc_prefix_spaces(codepoints, cp)
        write(PREFIX_SPACE * prefix_spaces)

    write(char)

    suffix_spaces = calc_suffix_spaces(
        combining_base, codepoints, is_wide, cp, prefix_spaces
    )

    write(SUFFIX_SPACE * suffix_spaces)


def gen_coverage_section(
    combining_base,
    show_gaps,
    show_position_headers,
    codepoints,
    wide_blocks,
):
    """Generate a single coverage section."""
    last_line = None
    last_printed_block = None
    last_width_mode = None

    lines_with_codepoints = {}
    for cp in codepoints:
        line = (cp // 16) * 16
        if line not in lines_with_codepoints:
            lines_with_codepoints[line] = []
        lines_with_codepoints[line].append(cp)

    for line, line_codepoints in sorted(lines_with_codepoints.items()):
        gap_here = last_line is not None and line != last_line + 16
        if show_gaps and gap_here:
            write("\n")

        segments = []

        def append(start, end, name):
            if any(line + i in codepoints for i in range(start, end)):
                segments.append((start, end, name))

        current_segment_start = 0
        current_block_name = None
        for offset in range(16):
            cp_check = line + offset
            block_name = find_block_name(cp_check)
            if block_name != current_block_name:
                if current_block_name is not None:
                    append(current_segment_start, offset, current_block_name)
                current_segment_start = offset
                current_block_name = block_name

        if current_block_name is not None:
            append(current_segment_start, 16, current_block_name)

        if not segments:
            continue

        hex_len = len(f"{line:X}")
        width = max(4, hex_len)
        prefix = " U+" if hex_len <= 4 else "U+"
        hex_format = f"{line:0{width}X}"
        suffix = "  " if hex_len <= 5 else " "

        for seg_start, seg_end, seg_block in segments:
            is_wide = in_wide_block(
                wide_blocks, line + seg_start, line + seg_end
            )

            if show_position_headers and last_width_mode != is_wide:
                if is_wide:
                    write(f"\n{POSITION_HEADER_WIDE}\n\n")
                else:
                    write(f"\n{POSITION_HEADER_NARROW}\n\n")

            last_width_mode = is_wide

            if seg_block != last_printed_block:
                write(f"      ▾  {seg_block}\n")
                last_printed_block = seg_block

            write(f"{prefix}{hex_format}{suffix}")

            write(" " * (seg_start * (3 if is_wide else 2)))

            for offset in range(seg_start, seg_end):
                cp = line + offset
                if cp in codepoints:
                    write_codepoint(combining_base, codepoints, is_wide, cp)

                    if offset < 15:
                        advance = codepoints[cp][0]
                        expected_advance = 2048 if is_wide else 1024
                        overhang = max(0, advance - expected_advance)
                        remaining = max(0, 1024 - overhang)
                        write(" " * math.ceil(remaining / 1024))
                else:
                    write("  " if is_wide else " ")
                    if offset < 15:
                        write(" ")

            write("\n")

        last_line = line

    return last_width_mode


def gen_coverage_file(
    combining_base,
    show_gaps,
    show_position_headers,
    font_name,
    codepoints,
):
    """Generate the coverage file."""
    eprintf(f"\nGenerating coverage...")
    eprintf(f"  Show gaps: {show_gaps}")
    eprintf(f"  Combining base: '{combining_base}'")

    wide_blocks = calc_wide_blocks(codepoints)

    write(f"\n\n{font_name} coverage\n\n\n")

    last_block_wide = gen_coverage_section(
        combining_base,
        show_gaps,
        show_position_headers,
        codepoints,
        wide_blocks,
    )

    if last_block_wide:
        write(f"\n\n{POSITION_HEADER_WIDE}\n")
    else:
        write(f"\n\n{POSITION_HEADER_NARROW}\n")


def get_metrics(font, cp):
    for table in font["cmap"].tables:
        cmap = table.cmap
        if cp not in cmap:
            continue
        glyph_name = cmap[cp]
        if glyph_name not in font["hmtx"].metrics:
            continue
        advance, lsb = font["hmtx"].metrics[glyph_name]

        # TTF fonts have a glyf table
        if "glyf" in font:
            glyf_table = font["glyf"]
            if glyph_name in glyf_table:
                glyph = glyf_table[glyph_name]
                xmax = getattr(glyph, "xMax", advance)
                return (advance, lsb, xmax)
        # OTF fonts have CFF or CFF2 tables
        elif "CFF " in font:
            cff = font["CFF "].cff
            charstrings = cff.topDictIndex[0].CharStrings
            if glyph_name in charstrings:
                charstring = charstrings[glyph_name]
                bounds = charstring.calcBounds(charstrings)
                if bounds:
                    xmax = bounds[2]  # bounds = (xMin, yMin, xMax, yMax)
                else:
                    xmax = advance
                return (advance, lsb, xmax)
        elif "CFF2" in font:
            cff2 = font["CFF2"].cff
            charstrings = cff2.topDictIndex[0].CharStrings
            if glyph_name in charstrings:
                charstring = charstrings[glyph_name]
                bounds = charstring.calcBounds(charstrings)
                if bounds:
                    xmax = bounds[2]
                else:
                    xmax = advance
                return (advance, lsb, xmax)


def build_codepoints_table(fonts, merged_codepoints):
    codepoints = {}
    first_weight = next(iter(fonts))

    for cp in merged_codepoints:
        if not is_printable(cp):
            continue
        for weight, font in fonts.items():
            metrics = get_metrics(font, cp)
            if metrics:
                if weight != first_weight:
                    eprintf(
                        f"U+{cp:X} ({chr(cp)}) found in {weight.title()} but not {first_weight.title()}"
                    )
                codepoints[cp] = metrics
                break
        if cp not in codepoints:
            eprintf(f"U+{cp:X} ({chr(cp)}) no metrics")
    return codepoints


def extract_and_merge_codepoints(fonts):
    """Extract codepoints from all font weights."""
    weight_codepoints = {}
    first_weight = next(iter(fonts))
    if first_weight != "regular":
        eprintf(
            f"WARNING: First font weight is {first_weight.title()}, expected Regular"
        )

    for weight in fonts.keys():
        weight_name = weight.replace("_", "-").title()
        eprintf(f"Extracting {weight_name} weight codepoints...")
        weight_codepoints[weight] = {
            cp for table in fonts[weight]["cmap"].tables for cp in table.cmap
        }
        eprintf(f"  {weight_name}: {len(weight_codepoints[weight])} glyphs")

    eprintf(f"\nMerging all weights...")
    merged_codepoints = weight_codepoints[first_weight].copy()
    for weight in weight_codepoints.keys():
        if weight != first_weight:
            merged_codepoints.update(weight_codepoints[weight])
    eprintf(f"  Total merged glyphs: {len(merged_codepoints)}")

    return merged_codepoints


def get_font_family(font):
    """Extract the font family name from a TTFont object."""
    for record in font["name"].names:
        if record.nameID == 1:
            return record.toUnicode()
    return None


def get_font_style(font):
    """Get the font style from a TTFont object."""
    for record in font["name"].names:
        if record.nameID == 2:
            return record.toUnicode()
    return None


def get_full_font_name(font):
    """Get the complete font name (family + style) from a TTFont object."""
    # Name ID 4 is the full font name (e.g., "PragmataPro Liga Bold")
    for record in font["name"].names:
        if record.nameID == 4:
            return record.toUnicode()
    
    # Fallback: combine family and style
    family = get_font_family(font)
    style = get_font_style(font)
    if family and style:
        return f"{family} {style}"
    return family or "Unknown"


def get_font_version(font):
    """Extract the font version from a TTFont object."""
    for record in font["name"].names:
        if record.nameID == 5:
            version_str = record.toUnicode()
            version_str = version_str.replace("Version ", "").strip()
            return version_str
    return "Unknown"


def get_font_format(font):
    """Determine if font is OTF or TTF based on outline format."""
    if "glyf" in font:
        return "TTF"
    elif "CFF " in font or "CFF2" in font:
        return "OTF"
    else:
        return "Unknown"


def load_and_validate_fonts(font_paths):
    """Load and validate font files, returning weights dict, font objects, and full font name."""
    weights = {}
    fonts = {}
    font_name = None

    for font_path in font_paths:
        path = Path(font_path)
        if not path.exists():
            eprintf(f"Error: Font file not found: {font_path}")
            sys.exit(1)

        try:
            font = TTFont(path)
        except Exception as e:
            eprintf(f"Error: Failed to load font file: {font_path}")
            eprintf(f"  {e}")
            sys.exit(1)

        # Get full name with style
        full_name = get_full_font_name(font)
        version = get_font_version(font)
        format_type = get_font_format(font)
        complete_name = f"{full_name} ({version}, {format_type})"
        
        style = get_font_style(font)

        if font_name is None:
            font_name = complete_name
        elif font_name != complete_name:
            eprintf(f"Warning: Multiple font names.")
            eprintf(f"  Expected: {font_name}")
            eprintf(f"  Found:    {complete_name} in {font_path}")

        style_key = style.lower() if style else "regular"
        if style_key in weights:
            eprintf(
                f"Warning: Multiple {style_key} fonts specified, using first one"
            )
        else:
            weights[style_key] = path
            fonts[style_key] = font

    eprintf(f"Font name: {font_name}")
    eprintf(f"Fonts loaded:")
    for style, path in weights.items():
        if path:
            eprintf(f"  {style.replace('_', '-').title()}: {path}")

    return font_name, fonts


FONT_EXTENSIONS = {".ttf", ".otf"}
RTF_FONT_SIZE_PT = 20
RTF_MARGIN_TWIPS = 720  # 0.5 inch
RTF_MIN_PAPER_TWIPS = 12240  # 8.5 inch
RTF_MAX_PAPER_TWIPS = 31680  # 22 inch (Word limit)


def generate_coverage(font_paths, args):
    """Load fonts and write the coverage document to stdout.

    Returns a dict with family, style and unitsPerEm of the first font.
    """
    font_name, fonts = load_and_validate_fonts(font_paths)
    try:
        first_font = next(iter(fonts.values()))
        info = {
            "family": get_font_family(first_font) or "Unknown",
            "style": get_font_style(first_font) or "Regular",
            "upm": first_font["head"].unitsPerEm,
        }

        codepoints = extract_and_merge_codepoints(fonts)

        if ord(args.combining_base) not in codepoints:
            eprintf(f"Combining base ({args.combining_base}) not found in font.")
            sys.exit(1)

        codepoints = build_codepoints_table(fonts, codepoints)

        gen_coverage_file(
            args.combining_base,
            args.show_gaps,
            args.show_position_headers,
            font_name,
            codepoints,
        )
        return info
    finally:
        for font in fonts.values():
            font.close()


def rtf_escape(text):
    """Escape text for RTF. Non-ASCII characters become \\uN? sequences."""
    out = []
    for ch in text:
        cp = ord(ch)
        if ch in "\\{}":
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\par\n")
        elif 0x20 <= cp <= 0x7E:
            out.append(ch)
        else:
            if cp > 0xFFFF:
                cp -= 0x10000
                units = [0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF)]
            else:
                units = [cp]
            for unit in units:
                if unit > 32767:
                    unit -= 65536  # RTF uses signed 16-bit values
                out.append(f"\\u{unit}?")
    return "".join(out)


def build_rtf(text, info, size_pt):
    """Build an RTF document that shows text in the analyzed font."""
    font_name = rtf_escape(info["family"].replace(";", ""))
    style = info["style"].lower()
    bold = "\\b" if "bold" in style else ""
    italic = "\\i" if ("italic" in style or "oblique" in style) else ""

    # Make the page wide enough, so that no line wraps: one column is
    # 1024 font units wide in the text layout.
    column_pt = size_pt * 1024 / info["upm"]
    longest = max((len(line) for line in text.split("\n")), default=0)
    width = int((longest + 2) * column_pt * 20) + 2 * RTF_MARGIN_TWIPS
    width = min(max(width, RTF_MIN_PAPER_TWIPS), RTF_MAX_PAPER_TWIPS)

    return (
        "{\\rtf1\\ansi\\ansicpg1252\\uc1\\deff0\n"
        f"{{\\fonttbl{{\\f0\\fmodern\\fcharset0 {font_name};}}}}\n"
        f"\\paperw{width}\\paperh15840"
        f"\\margl{RTF_MARGIN_TWIPS}\\margr{RTF_MARGIN_TWIPS}"
        f"\\margt{RTF_MARGIN_TWIPS}\\margb{RTF_MARGIN_TWIPS}\n"
        f"\\pard\\plain\\f0\\fs{size_pt * 2}{bold}{italic} "
        f"{rtf_escape(text)}"
        "}\n"
    )


def find_font_files(root):
    """Find all .ttf and .otf files under root, recursively."""
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in FONT_EXTENSIONS
    )


def output_path_for(font_path, root, output_dir, used):
    """Mirror the folder structure of root inside output_dir."""
    relative_dir = font_path.parent.relative_to(root)
    out_path = output_dir / relative_dir / (font_path.stem + ".txt")
    # Foo.ttf and Foo.otf in the same folder would give the same name.
    if out_path in used:
        out_path = output_dir / relative_dir / (font_path.name + ".txt")
    used.add(out_path)
    return out_path


def run_recursive(args):
    """Write one coverage .txt file per font found under a folder."""
    if len(args.font_paths) != 1:
        eprintf("Error: --recursive needs exactly one folder.")
        sys.exit(1)

    root = Path(args.font_paths[0])
    if not root.is_dir():
        eprintf(f"Error: Not a folder: {root}")
        sys.exit(1)

    font_files = find_font_files(root)
    if not font_files:
        eprintf(f"Error: No .ttf or .otf files found in {root}")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    used = set()
    failed = []

    for number, font_path in enumerate(font_files, 1):
        out_path = output_path_for(font_path, root, output_dir, used)
        rtf_path = out_path.with_suffix(".rtf")
        eprintf(f"\n[{number}/{len(font_files)}] {font_path}")

        try:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                info = generate_coverage([font_path], args)
            text = buffer.getvalue()

            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8")
            rtf_path.write_text(
                build_rtf(text, info, RTF_FONT_SIZE_PT), encoding="ascii"
            )
        except (SystemExit, Exception) as e:
            # load_and_validate_fonts() calls sys.exit() on bad fonts;
            # in batch mode we log the failure and go on with the next font.
            if not isinstance(e, SystemExit):
                eprintf(f"Error: {e}")
            eprintf(f"  FAILED: {font_path}")
            out_path.unlink(missing_ok=True)
            rtf_path.unlink(missing_ok=True)
            failed.append(font_path)
            continue

        eprintf(f"  Written: {out_path}")
        eprintf(f"  Written: {rtf_path}")

    eprintf(f"\nDone: {len(font_files) - len(failed)} written, {len(failed)} failed.")
    for font_path in failed:
        eprintf(f"  Failed: {font_path}")
    if failed:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Generate Unicode coverage file for a font"
    )
    parser.add_argument(
        "font_paths",
        nargs="+",
        help=(
            "Font file paths; they will be searched in order for codepoints. "
            "With --recursive: one folder to scan."
        ),
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help=(
            "Scan a folder and its subfolders for .ttf/.otf files and write "
            "one .txt and one .rtf file per font (default: off)"
        ),
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="coverage_output",
        help=(
            "Output folder for --recursive; subfolder structure is mirrored. "
            "Existing files are overwritten (default: coverage_output)"
        ),
    )
    parser.add_argument(
        "--combining-base",
        default="◌",
        help="Base character for combining characters (default: ◌)",
    )
    parser.add_argument(
        "--show-gaps",
        action="store_true",
        help="Show blank lines between coverage gaps (default: off)",
    )
    parser.add_argument(
        "--show-position-headers",
        action="store_true",
        help="Show Position headers when transitioning between narrow/wide blocks (default: off)",
    )
    args = parser.parse_args()

    if args.recursive:
        run_recursive(args)
    else:
        generate_coverage(args.font_paths, args)


if __name__ == "__main__":
    main()
