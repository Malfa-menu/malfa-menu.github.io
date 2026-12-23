"""Small writers for Excel (.xlsx) and Word (.docx) files, standard library only.

Just what Malfa's reports need: right-to-left sheets and pages, styled cells, formulas with their results,
pictures, merged cells, print setup, tables with a repeating header row, and page numbers.
"""
import io
import struct
import zipfile
from xml.sax.saxutils import escape as _esc

FONT = "Arial"   # carries Arabic on Windows, macOS, iOS and Android alike
EMU = 9525       # per pixel at 96 dpi


def esc(v):
    return _esc("".join(ch for ch in str(v) if ch in "\t\n" or ord(ch) >= 32), {'"': "&quot;"})


def png_size(data):
    return struct.unpack(">II", data[16:24])


def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data if isinstance(data, bytes) else data.encode("utf-8"))
    return buf.getvalue()


HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"


def _rels(items):
    return (HEAD + f'<Relationships xmlns="{PKG}/relationships">'
            + "".join(f'<Relationship Id="{i}" Type="{t}" Target="{g}"/>' for i, t, g in items) + "</Relationships>")


def _core(title, when):
    stamp = when.replace(" ", "T") + "Z" if when else "2026-01-01T00:00:00Z"
    return (HEAD + f'<cp:coreProperties xmlns:cp="{PKG}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{esc(title)}</dc:title><dc:creator>Malfa HR</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created></cp:coreProperties>')


# ================================================================= Excel
def col(i):
    """1 → A, 27 → AA."""
    out = ""
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(65 + r) + out
    return out


class F:
    """A formula with the value it gives now, so previews that do not calculate still show it."""
    def __init__(self, formula, value):
        self.formula, self.value = formula, value


class Sheet:
    def __init__(self, book, name):
        self.book, self.name = book, name
        self.cells, self.heights, self.widths, self.merges, self.pictures = {}, {}, {}, [], []
        self.freeze = None          # (rows, columns)
        self.title_rows = None      # (first, last) repeated on every printed page
        self.landscape = True

    def set(self, r, c, value=None, **style):
        self.cells[(r, c)] = (value, self.book.style(style))

    def fill_row(self, r, c1, c2, **style):
        for c in range(c1, c2 + 1):
            if (r, c) not in self.cells:
                self.set(r, c, None, **style)

    def merge(self, r1, c1, r2, c2):
        if (r1, c1) != (r2, c2):
            self.merges.append(f"{col(c1)}{r1}:{col(c2)}{r2}")

    def picture(self, data, r, c, height_px, dx=0, dy=0):
        w, h = png_size(data)
        self.pictures.append((data, r, c, int(height_px * w / h), height_px, dx, dy))

    def xml(self, rid_drawing):
        rows = {}
        for (r, c), cell in self.cells.items():
            rows.setdefault(r, {})[c] = cell
        for r in self.heights:
            rows.setdefault(r, {})
        out = [HEAD, '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" ', f'xmlns:r="{R_NS}">',
               '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>',
               '<sheetViews><sheetView rightToLeft="1" showGridLines="0" workbookViewId="0"',
               ' tabSelected="1">' if self.book.sheets[0] is self else ">"]
        if self.freeze:
            fr, fc = self.freeze
            at = f"{col(fc + 1)}{fr + 1}"
            out.append('<pane ' + (f'xSplit="{fc}" ' if fc else "") + f'ySplit="{fr}" topLeftCell="{at}" '
                       f'activePane="{"bottomRight" if fc else "bottomLeft"}" state="frozen"/>')
        out.append('</sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/>')
        if self.widths:
            out.append("<cols>" + "".join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>' for c, w in sorted(self.widths.items())) + "</cols>")
        out.append("<sheetData>")
        for r in sorted(rows):
            ht = f' ht="{self.heights[r]}" customHeight="1"' if r in self.heights else ""
            out.append(f'<row r="{r}"{ht}>')
            for c in sorted(rows[r]):
                v, st = rows[r][c]
                ref = f'{col(c)}{r}'
                if v is None or v == "":
                    out.append(f'<c r="{ref}" s="{st}"/>')
                elif isinstance(v, F):
                    if isinstance(v.value, str):
                        out.append(f'<c r="{ref}" s="{st}" t="str"><f>{esc(v.formula)}</f><v>{esc(v.value)}</v></c>')
                    else:
                        out.append(f'<c r="{ref}" s="{st}"><f>{esc(v.formula)}</f><v>{v.value!r}</v></c>')
                elif isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append(f'<c r="{ref}" s="{st}"><v>{v!r}</v></c>')
                else:
                    out.append(f'<c r="{ref}" s="{st}" t="s"><v>{self.book.text(str(v))}</v></c>')
            out.append("</row>")
        out.append("</sheetData>")
        if self.merges:
            out.append(f'<mergeCells count="{len(self.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in self.merges) + "</mergeCells>")
        out.append('<printOptions horizontalCentered="1"/><pageMargins left="0.4" right="0.4" top="0.4" bottom="0.55" header="0.2" footer="0.25"/>'
                   f'<pageSetup paperSize="9" orientation="{"landscape" if self.landscape else "portrait"}" fitToWidth="1" fitToHeight="0"/>'
                   f'<headerFooter><oddFooter>&amp;L&amp;8&amp;P / &amp;N&amp;R&amp;8{esc(self.book.footer.replace("&", "&&"))}</oddFooter></headerFooter>')
        if rid_drawing:
            out.append(f'<drawing r:id="{rid_drawing}"/>')
        out.append("</worksheet>")
        return "".join(out)


class Book:
    def __init__(self, title, footer="", when=None):
        self.title, self.footer, self.when = title, footer, when
        self.sheets, self.strings, self.string_ids = [], [], {}
        self.styles = {(): 0}

    def sheet(self, name):
        s = Sheet(self, name)
        self.sheets.append(s)
        return s

    def text(self, v):
        if v not in self.string_ids:
            self.string_ids[v] = len(self.strings)
            self.strings.append(v)
        return self.string_ids[v]

    def style(self, st):
        key = tuple(sorted(st.items()))
        return self.styles.setdefault(key, len(self.styles))

    def _styles_xml(self):
        fonts, fills, borders, fmts = [], ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>'], [], []

        def idx(lst, item):
            if item not in lst:
                lst.append(item)
            return lst.index(item)

        def font(d):
            return ("<font>" + ("<b/>" if d.get("bold") else "") + f'<sz val="{d.get("size", 11)}"/><color rgb="FF{d.get("color", "282828")}"/>'
                    f'<name val="{FONT}"/><family val="2"/></font>')

        def border(d):
            def side(n):
                b = d.get(n)     # "thin:DDDDDD"
                if not b:
                    return f"<{n}/>"
                kind, color = b.split(":")
                return f'<{n} style="{kind}"><color rgb="FF{color}"/></{n}>'
            return "<border>" + "".join(side(n) for n in ("left", "right", "top", "bottom")) + "<diagonal/></border>"
        idx(fonts, font({}))
        idx(borders, border({}))
        xfs = []
        for key in sorted(self.styles, key=self.styles.get):
            d = dict(key)
            fi = idx(fonts, font(d))
            li = idx(fills, f'<fill><patternFill patternType="solid"><fgColor rgb="FF{d["fill"]}"/><bgColor indexed="64"/></patternFill></fill>') if d.get("fill") else 0
            bi = idx(borders, border(d))
            ni = 164 + idx(fmts, d["fmt"]) if d.get("fmt") else 0
            wrap = ' wrapText="1"' if d.get("wrap") else ""
            ind = f' indent="{d["indent"]}"' if d.get("indent") else ""
            al = f'<alignment horizontal="{d.get("h", "right")}" vertical="{d.get("v", "center")}" readingOrder="{1 if d.get("fmt") else 2}"{wrap}{ind}/>'
            xfs.append(f'<xf numFmtId="{ni}" fontId="{fi}" fillId="{li}" borderId="{bi}" xfId="0" applyNumberFormat="1" applyFont="1" '
                       f'applyFill="1" applyBorder="1" applyAlignment="1">{al}</xf>')
        nf = f'<numFmts count="{len(fmts)}">' + "".join(f'<numFmt numFmtId="{164 + i}" formatCode="{esc(f)}"/>' for i, f in enumerate(fmts)) + "</numFmts>" if fmts else ""
        return (HEAD + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + nf
                + f'<fonts count="{len(fonts)}">{"".join(fonts)}</fonts><fills count="{len(fills)}">{"".join(fills)}</fills>'
                f'<borders count="{len(borders)}">{"".join(borders)}</borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(xfs)}">{"".join(xfs)}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')

    def save(self):
        ss = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ct = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
              '<Default Extension="xml" ContentType="application/xml"/>', '<Default Extension="png" ContentType="image/png"/>',
              '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
              '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
              '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>',
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>']
        files, media, wb_rels, tabs, names = [], {}, [], [], []
        for n, sh in enumerate(self.sheets, 1):
            rid = "rId1" if sh.pictures else None
            files.append((f"xl/worksheets/sheet{n}.xml", sh.xml(rid)))
            ct.append(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            wb_rels.append((f"rId{n}", R_NS + "/worksheet", f"worksheets/sheet{n}.xml"))
            tabs.append(f'<sheet name="{esc(sh.name)}" sheetId="{n}" r:id="rId{n}"/>')
            if sh.title_rows:
                a, b = sh.title_rows
                q = sh.name.replace("'", "''")
                names.append(f'<definedName name="_xlnm.Print_Titles" localSheetId="{n - 1}">\'{esc(q)}\'!${a}:${b}</definedName>')
            if sh.pictures:
                files.append((f"xl/worksheets/_rels/sheet{n}.xml.rels", _rels([("rId1", R_NS + "/drawing", f"../drawings/drawing{n}.xml")])))
                ct.append(f'<Override PartName="/xl/drawings/drawing{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>')
                anchors, rels = [], []
                for k, (data, r, c, w, h, dx, dy) in enumerate(sh.pictures, 1):
                    name = media.setdefault(data, f"image{len(media) + 1}.png")
                    rels.append((f"rId{k}", R_NS + "/image", f"../media/{name}"))
                    anchors.append(
                        f'<xdr:oneCellAnchor><xdr:from><xdr:col>{c - 1}</xdr:col><xdr:colOff>{dx * EMU}</xdr:colOff><xdr:row>{r - 1}</xdr:row>'
                        f'<xdr:rowOff>{dy * EMU}</xdr:rowOff></xdr:from><xdr:ext cx="{w * EMU}" cy="{h * EMU}"/><xdr:pic><xdr:nvPicPr>'
                        f'<xdr:cNvPr id="{k + 1}" name="{name}" descr="ملفى"/><xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>'
                        f'<xdr:blipFill><a:blip r:embed="rId{k}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill><xdr:spPr><a:xfrm><a:off x="0" y="0"/>'
                        f'<a:ext cx="{w * EMU}" cy="{h * EMU}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/></xdr:oneCellAnchor>')
                files.append((f"xl/drawings/drawing{n}.xml", HEAD + '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
                              f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{R_NS}">' + "".join(anchors) + "</xdr:wsDr>"))
                files.append((f"xl/drawings/_rels/drawing{n}.xml.rels", _rels(rels)))
        k = len(self.sheets)
        wb_rels += [(f"rId{k + 1}", R_NS + "/styles", "styles.xml"), (f"rId{k + 2}", R_NS + "/sharedStrings", "sharedStrings.xml")]
        head = [("[Content_Types].xml", HEAD + f'<Types xmlns="{PKG}/content-types">' + "".join(ct) + "</Types>"),
                ("_rels/.rels", _rels([("rId1", R_NS + "/officeDocument", "xl/workbook.xml"),
                                       ("rId2", PKG + "/relationships/metadata/core-properties", "docProps/core.xml")])),
                ("docProps/core.xml", _core(self.title, self.when)),
                ("xl/workbook.xml", HEAD + f'<workbook xmlns="{ss}" xmlns:r="{R_NS}"><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="28000" windowHeight="16000"/></bookViews>'
                 f'<sheets>{"".join(tabs)}</sheets>' + (f'<definedNames>{"".join(names)}</definedNames>' if names else "") + '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>'),
                ("xl/_rels/workbook.xml.rels", _rels(wb_rels)), ("xl/styles.xml", self._styles_xml()),
                ("xl/sharedStrings.xml", HEAD + f'<sst xmlns="{ss}" uniqueCount="{len(self.strings)}">'
                 + "".join(f'<si><t xml:space="preserve">{esc(t)}</t></si>' for t in self.strings) + "</sst>")]
        return _zip(head + files + [(f"xl/media/{name}", data) for data, name in media.items()])


# ================================================================== Word
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def run(text, size=None, bold=False, color=None, rtl=True):
    pr = f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>'
    pr += "<w:b/><w:bCs/>" if bold else ""
    pr += f'<w:color w:val="{color}"/>' if color else ""
    pr += f'<w:sz w:val="{int(size * 2)}"/><w:szCs w:val="{int(size * 2)}"/>' if size else ""
    pr += "<w:rtl/>" if rtl else ""
    return f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{esc(text)}</w:t></w:r>'


JC = {"start": "left", "center": "center", "end": "right"}   # in a right-to-left paragraph Word's "left" is the leading side


def par(content="", align="start", before=0, after=0, style=None, keep=False, line=None, ltr=False):
    """A right-to-left paragraph (`ltr` for figures, so a sign stays on their left). `align`: start (right), center or end (left)."""
    return ("<w:p><w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + ("<w:keepNext/>" if keep else "") + ("" if ltr else "<w:bidi/>")
            + f'<w:spacing w:before="{before}" w:after="{after}"' + (f' w:line="{line}" w:lineRule="exact"' if line else "") + "/>"
            f'<w:jc w:val="{JC[align]}"/></w:pPr>{content}</w:p>')


def cell(content, width, fill=None, span=1, valign="center", top=None, bottom=None):
    b = "".join(f'<w:{n} w:val="single" w:sz="{v.split(":")[0]}" w:space="0" w:color="{v.split(":")[1]}"/>' for n, v in (("top", top), ("bottom", bottom)) if v)
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "")
            + (f"<w:tcBorders>{b}</w:tcBorders>" if b else "") + (f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else "")
            + f'<w:vAlign w:val="{valign}"/></w:tcPr>{content}</w:tc>')


def row(cells, height=None, exact=False, header=False):
    pr = "<w:cantSplit/>" + (f'<w:trHeight w:val="{height}" w:hRule="{"exact" if exact else "atLeast"}"/>' if height else "") + ("<w:tblHeader/>" if header else "")
    return f'<w:tr><w:trPr>{pr}</w:trPr>{"".join(cells)}</w:tr>'


def table(widths, rows, pad=80):
    return ('<w:tbl><w:tblPr><w:bidiVisual/>' f'<w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:top w:w="40" w:type="dxa"/><w:left w:w="{pad}" w:type="dxa"/><w:bottom w:w="40" w:type="dxa"/><w:right w:w="{pad}" w:type="dxa"/></w:tblCellMar>'
            "</w:tblPr><w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + f'</w:tblGrid>{"".join(rows)}</w:tbl>')


class Doc:
    def __init__(self, title, footer="", when=None):
        self.title, self.footer, self.when = title, footer, when
        self.body, self.media = [], []

    def add(self, *xml):
        self.body.extend(xml)

    def picture(self, data, height_px, alt="ملفى"):
        w, h = png_size(data)
        w = int(height_px * w / h)
        self.media.append(data)
        k = len(self.media)
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{w * EMU}" cy="{height_px * EMU}"/>'
                f'<wp:docPr id="{k}" name="pic{k}" descr="{esc(alt)}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{k}" name="pic{k}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rImg{k}"/>'
                f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w * EMU}" cy="{height_px * EMU}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def save(self, margin=794):
        ns = (f'xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
              'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
        width = 16838 - 2 * margin
        fld = lambda code: ("".join(f'<w:r><w:rPr><w:color w:val="7A7A7A"/><w:sz w:val="17"/><w:szCs w:val="17"/></w:rPr>{x}</w:r>' for x in (
            '<w:fldChar w:fldCharType="begin"/>', f'<w:instrText xml:space="preserve"> {code} </w:instrText>',
            '<w:fldChar w:fldCharType="separate"/>', "<w:t>1</w:t>", '<w:fldChar w:fldCharType="end"/>')))
        footer = (HEAD + f'<w:ftr {ns}><w:p><w:pPr><w:pStyle w:val="Footer"/><w:pBdr><w:top w:val="single" w:sz="6" w:space="6" w:color="F15A24"/></w:pBdr>'
                  f'<w:tabs><w:tab w:val="right" w:pos="{width}"/></w:tabs><w:bidi/></w:pPr>' + run(self.footer, 8.5, color="7A7A7A")
                  + "<w:r><w:tab/></w:r>" + run("صفحة ", 8.5, color="7A7A7A") + fld("PAGE") + run(" من ", 8.5, color="7A7A7A") + fld("NUMPAGES") + "</w:p></w:ftr>")
        doc = (HEAD + f'<w:document {ns}><w:body>{"".join(self.body)}<w:sectPr><w:footerReference w:type="default" r:id="rFoot"/>'
               f'<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="680" w:right="{margin}" w:bottom="850" w:left="{margin}" w:header="400" w:footer="400" w:gutter="0"/>'
               '<w:bidi/></w:sectPr></w:body></w:document>')
        f = f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/>'
        styles = (HEAD + f'<w:styles xmlns:w="{W_NS}"><w:docDefaults><w:rPrDefault><w:rPr>{f}<w:color w:val="282828"/><w:sz w:val="21"/><w:szCs w:val="21"/>'
                  '<w:lang w:val="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0"/></w:pPr></w:pPrDefault></w:docDefaults>'
                  '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:qFormat/><w:rPr><w:b/><w:bCs/><w:sz w:val="44"/><w:szCs w:val="44"/></w:rPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>'
                  '<w:pPr><w:keepNext/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:bCs/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/></w:style></w:styles>')
        wt = "application/vnd.openxmlformats-officedocument.wordprocessingml."
        files = [("[Content_Types].xml", HEAD + f'<Types xmlns="{PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                  '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
                  f'<Override PartName="/word/document.xml" ContentType="{wt}document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{wt}styles+xml"/>'
                  f'<Override PartName="/word/footer1.xml" ContentType="{wt}footer+xml"/>'
                  '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'),
                 ("_rels/.rels", _rels([("rId1", R_NS + "/officeDocument", "word/document.xml"),
                                        ("rId2", PKG + "/relationships/metadata/core-properties", "docProps/core.xml")])),
                 ("docProps/core.xml", _core(self.title, self.when)), ("word/document.xml", doc), ("word/styles.xml", styles), ("word/footer1.xml", footer),
                 ("word/_rels/document.xml.rels", _rels([("rStyles", R_NS + "/styles", "styles.xml"), ("rFoot", R_NS + "/footer", "footer1.xml")]
                                                       + [(f"rImg{k}", R_NS + "/image", f"media/image{k}.png") for k in range(1, len(self.media) + 1)]))]
        return _zip(files + [(f"word/media/image{k}.png", d) for k, d in enumerate(self.media, 1)])
