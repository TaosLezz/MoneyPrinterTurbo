"""Portable reports with embedded stills only. No browser process or external URLs."""

from base64 import b64encode
from html import escape
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont


def summary(data):
    audio = data["audio"]
    source = (
        "Mốc dựng đã xác minh"
        if data["source"] == "studio"
        else "Mốc ước lượng từ hình ảnh"
    )
    if not audio["present"]:
        sound = "Không có âm thanh"
    else:
        tempo = (
            f"{audio['bpm_est']} BPM ước tính" if audio["bpm_est"] else "Chưa rõ BPM"
        )
        sound = f"Đỉnh {audio['peak_dbfs']} dBFS   ·   RMS {audio['rms_dbfs']} dBFS   ·   {len(audio['pauses'])} khoảng lặng   ·   {tempo}"
    return source, sound


def label(shot):
    return f"Cảnh {shot['id']:02}    {shot['start']:.2f} – {shot['end']:.2f} s    ·    {shot['duration']:.2f} s"


def offline_html(data, strips, wave):
    def image(raw):
        return (
            '<img alt="Khung hình" src="data:image/jpeg;base64,'
            + b64encode(raw).decode()
            + '">'
        )

    source, sound = summary(data)
    body = "".join(
        f"<article><h2>{escape(label(s))}</h2>{image(raw)}<b>{escape(' · '.join(s['checks']))}</b></article>"
        for s, raw in zip(data["shots"], strips, strict=True)
    )
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Phân tích video | MoneyPrinterTurbo</title>
<style>body{{max-width:960px;margin:3em auto;padding:0 16px;color:#163446;font:16px/1.45 system-ui}}
small,b{{color:#086c63}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}}
article{{break-inside:avoid;background:#f0f6f5;border-radius:10px;padding:12px}}h2{{font-size:16px}}img{{display:block;width:100%;object-fit:contain;max-height:260px}}
@media print{{body{{margin:0}}section{{display:block}}article{{margin-bottom:1em}}}}</style>
<small>MONEYPRINTERTURBO   /   STUDIO TIẾNG VIỆT</small>
<h1>{len(strips)} cảnh · {data['duration']:.2f} giây · {data['width']} × {data['height']}</h1>
<p>{escape(source)}. Mỗi cảnh có ba ảnh tại 10%, 50% và 90% thời lượng.</p>
<p>{escape(sound)}</p>{image(wave)}<p>Vạch cam đánh dấu ranh giới cảnh. Khoảng lặng được tính dưới −35 dBFS từ 0,46 giây.</p>
<section>{body}</section></html>""".encode(
        "utf8"
    )


def pdf_report(data, strips, wave):
    # Raster pages keep renderer input inert and avoid embedding source file metadata.
    def font(size):
        for name in (
            "C:/Windows/Fonts/segoeui.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "DejaVuSans.ttf",
        ):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        raise ValueError("Thiếu phông chữ tiếng Việt để tạo PDF.")

    big, normal = font(37), font(23)
    source, sound = summary(data)
    pages = []
    for index, (shot, raw) in enumerate(zip(data["shots"], strips, strict=True)):
        if index % 6 == 0:
            page = Image.new("RGB", (1190, 1684), "white")
            pages.append(page)
            draw = ImageDraw.Draw(page)
            draw.text(
                (54, 46),
                "MONEYPRINTERTURBO    /    PHÂN TÍCH VIDEO",
                fill="#08766b",
                font=normal,
            )
            draw.text(
                (54, 98),
                f"{len(strips)} cảnh   ·   {data['duration']:.2f} giây   ·   {data['width']} × {data['height']}",
                fill="#132c37",
                font=big,
            )
            draw.text(
                (54, 170),
                source + "    /    Khung hình đầu, giữa và cuối cảnh",
                fill="#325456",
                font=normal,
            )
            draw.text((54, 214), sound, fill="#325456", font=normal)
            page.paste(Image.open(BytesIO(wave)).resize((1080, 106)), (54, 273))
            draw.text(
                (54, 1598),
                f"Vạch cam đánh dấu ranh giới cảnh.      •      Trang {len(pages)}",
                font=normal,
                fill="#325456",
            )
        x, y = 54 + 550 * (index % 2), 420 + 385 * ((index % 6) // 2)
        draw.text((x, y), label(shot), font=normal, fill="#132c37")
        im = Image.open(BytesIO(raw))
        scale = min(525 / im.width, 287 / im.height)
        page.paste(
            im.resize((round(im.width * scale), round(im.height * scale))), (x, y + 44)
        )
        draw.text((x, y + 333), " · ".join(shot["checks"]), font=normal, fill="#9d4900")
    buf = BytesIO()
    pages[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=144,
        title="Video review",
    )
    return buf.getvalue()
