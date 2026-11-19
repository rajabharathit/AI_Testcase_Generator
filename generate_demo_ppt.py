"""One-off script to generate the demo deck for the AI Test Case Generator.
Run once: python generate_demo_ppt.py
Output: AI_Test_Case_Generator_Demo.pptx
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR

# Ashley Furniture official brand palette: Orange #F48120 + White (+ charcoal for text)
ORANGE = RGBColor(0xF4, 0x81, 0x20)    # Ashley Furniture signature orange (Pantone 158C)
TAN = ORANGE                           # accent uses Ashley orange
WALNUT = ORANGE                        # header bar now uses Ashley orange (no brown)
CREAM = RGBColor(0xFF, 0xFF, 0xFF)     # background white
CHARCOAL = RGBColor(0x2B, 0x2B, 0x2B)  # body text (dark charcoal, for readability on white)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SAGE = RGBColor(0x8A, 0x8A, 0x8A)      # muted grey for footer/secondary text

HEAD_FONT = "Georgia"   # serif, furniture-brand feel
BODY_FONT = "Calibri"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank = prs.slide_layouts[6]


def add_bg(slide, color=CREAM):
    bg = slide.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = color
    bg.line.fill.background()
    bg.shadow.inherit = False
    slide.shapes._spTree.remove(bg._element)
    slide.shapes._spTree.insert(2, bg._element)
    return bg


def add_header(slide, title, subtitle=None):
    bar = slide.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(1.3))
    bar.fill.solid(); bar.fill.fore_color.rgb = WALNUT; bar.line.fill.background()
    bar.shadow.inherit = False
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.18), Inches(12), Inches(0.75))
    tf = tb.text_frame
    p = tf.paragraphs[0]
    run = p.add_run(); run.text = title
    run.font.size = Pt(30); run.font.bold = True; run.font.name = HEAD_FONT; run.font.color.rgb = WHITE
    if subtitle:
        tb2 = slide.shapes.add_textbox(Inches(0.6), Inches(0.78), Inches(12), Inches(0.4))
        p2 = tb2.text_frame.paragraphs[0]
        r2 = p2.add_run(); r2.text = subtitle
        r2.font.size = Pt(13); r2.font.italic = True; r2.font.name = BODY_FONT; r2.font.color.rgb = WHITE
    accent = slide.shapes.add_shape(1, 0, Inches(1.3), Inches(1.5), Pt(4))
    accent.fill.solid(); accent.fill.fore_color.rgb = CHARCOAL; accent.line.fill.background()
    accent.shadow.inherit = False


def add_bullets(slide, items, left=0.8, top=1.7, width=11.7, height=5.2, size=16,
                 title_color=WALNUT, text_color=CHARCOAL):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        if isinstance(item, tuple):
            heading, detail = item
            r1 = p.add_run(); r1.text = heading + "  "
            r1.font.bold = True; r1.font.size = Pt(size); r1.font.name = BODY_FONT; r1.font.color.rgb = title_color
            r2 = p.add_run(); r2.text = detail
            r2.font.size = Pt(size - 1); r2.font.name = BODY_FONT; r2.font.color.rgb = text_color
        else:
            r = p.add_run(); r.text = "•  " + item
            r.font.size = Pt(size); r.font.name = BODY_FONT; r.font.color.rgb = text_color


def add_footer(slide, page_no):
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(7.05), Inches(12), Inches(0.35))
    p = tb.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run(); r.text = "AI Test Case Generator  |  Internal Demo"
    r.font.size = Pt(10); r.font.name = BODY_FONT; r.font.color.rgb = SAGE
    tb2 = slide.shapes.add_textbox(Inches(12.3), Inches(7.05), Inches(0.6), Inches(0.35))
    p2 = tb2.text_frame.paragraphs[0]; p2.alignment = PP_ALIGN.RIGHT
    r2 = p2.add_run(); r2.text = str(page_no)
    r2.font.size = Pt(10); r2.font.name = BODY_FONT; r2.font.color.rgb = SAGE


# ---------- Slide 1: About This Tool ----------
s1 = prs.slides.add_slide(blank)
add_bg(s1)
add_header(s1, "About This Tool", "AI Test Case Generator — Project Demo")
add_bullets(s1, [
    ("What it is:", "A Streamlit app that turns Jira user stories into structured, review-ready test cases using AI."),
    ("The Problem:", "Writing test cases manually for every story is slow, repetitive, and inconsistent across testers."),
    ("The Approach:", "Fetch the story + acceptance criteria from Jira, find similar past stories/tests for context, let AI draft new test cases, then a human reviews and approves before saving."),
    ("Guided Workflow:", "Select Project -> Select Epic -> Select Story -> Generate & Review — a simple 4-step wizard."),
    ("The Outcome:", "Faster test coverage, consistent quality, and full traceability back to Jira stories and epics."),
], top=1.8, size=17)
add_footer(s1, 1)

# ---------- Slide 2: Tools & Technologies Used ----------
s2 = prs.slides.add_slide(blank)
add_bg(s2)
add_header(s2, "Tools & Technologies Used", "The stack powering the AI Test Case Generator")
add_bullets(s2, [
    ("Frontend / UI:", "Streamlit (Python web app framework) — wizard-style multi-step UI"),
    ("Project Tracking:", "Jira REST API v3 — fetch projects, epics, stories, and acceptance criteria"),
    ("Existing Test Cases:", "Xray Cloud API (GraphQL) — import existing test cases linked to stories"),
    ("Vector Storage / Cache:", "ChromaDB (local vector database) — caches stories/epics and enables semantic similarity search"),
    ("AI Generation:", "OpenAI GPT — generates new test cases using similar stories as context"),
    ("Supporting Libraries:", "pandas (data handling), openpyxl (Excel export), python-dotenv (config/secrets)"),
    ("Language:", "Python 3"),
], top=1.8, size=16)
add_footer(s2, 2)

# ---------- Slide 3: Architecture Diagram ----------
s3 = prs.slides.add_slide(blank)
add_bg(s3)
add_header(s3, "Architecture Diagram", "How the pieces fit together")


def add_box(slide, left, top, width, height, text, fill=WALNUT, font_color=WHITE, size=12):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shp.fill.solid(); shp.fill.fore_color.rgb = fill
    shp.line.color.rgb = TAN; shp.line.width = Pt(1.5)
    shp.shadow.inherit = False
    tf = shp.text_frame; tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = True; r.font.name = BODY_FONT; r.font.color.rgb = font_color
    return shp


def add_arrow(slide, x1, y1, x2, y2):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    conn.line.color.rgb = WALNUT
    conn.line.width = Pt(1.75)
    return conn


# Row 1: UI
ui = add_box(s3, 4.4, 1.75, 4.5, 0.65, "Streamlit Web UI (Wizard)", fill=ORANGE, font_color=WHITE, size=14)

# Row 2: Service layer
svc_y = 2.85
jira_svc = add_box(s3, 0.9, svc_y, 3.5, 0.65, "Jira Service\n(jira_service.py)", fill=WHITE, font_color=CHARCOAL, size=12)
chroma_svc = add_box(s3, 4.9, svc_y, 3.5, 0.65, "ChromaDB Storage\n(chroma_storage.py)", fill=WHITE, font_color=CHARCOAL, size=12)
xray_svc = add_box(s3, 8.9, svc_y, 3.5, 0.65, "Xray Client\n(xray_client.py)", fill=WHITE, font_color=CHARCOAL, size=12)

add_arrow(s3, 6.65, 2.4, 2.65, 2.85)
add_arrow(s3, 6.65, 2.4, 6.65, 2.85)
add_arrow(s3, 6.65, 2.4, 10.65, 2.85)

# Row 3: External systems / AI
ext_y = 4.05
jira_api = add_box(s3, 0.9, ext_y, 3.5, 0.65, "Jira REST API v3", fill=CHARCOAL, font_color=WHITE, size=12)
openai_api = add_box(s3, 4.9, ext_y, 3.5, 0.65, "OpenAI GPT\n(test case generation)", fill=CHARCOAL, font_color=WHITE, size=12)
xray_api = add_box(s3, 8.9, ext_y, 3.5, 0.65, "Xray Cloud API\n(GraphQL)", fill=CHARCOAL, font_color=WHITE, size=12)

add_arrow(s3, 2.65, 3.5, 2.65, 4.05)
add_arrow(s3, 6.65, 3.5, 6.65, 4.05)
add_arrow(s3, 10.65, 3.5, 10.65, 4.05)

# Row 4: Local persistence
persist = add_box(s3, 4.9, 5.25, 3.5, 0.6, "Local Chroma DB (./chroma_db)", fill=ORANGE, font_color=WHITE, size=12)
add_arrow(s3, 6.65, 3.5, 6.65, 5.25)

add_bullets(s3, [
    "Flow: user selects story in UI -> services fetch/cache data (Jira, ChromaDB, Xray) -> similar stories retrieved -> OpenAI drafts test cases -> reviewer approves -> saved back to ChromaDB.",
], top=6.2, size=12, text_color=SAGE)
add_footer(s3, 3)

prs.save("AI_Test_Case_Generator_Demo.pptx")
print("Saved AI_Test_Case_Generator_Demo.pptx")
