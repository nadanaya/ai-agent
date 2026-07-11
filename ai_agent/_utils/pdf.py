from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet

def generate_pdf(report, payload, filename=None):
    if not filename:
        filename = f"report_{payload.get('project_info', {}).get('name', 'unknown')}.pdf"
    doc = SimpleDocTemplate(filename, pagesize=letter)
    styles = getSampleStyleSheet()
    story = [Paragraph(report, styles["Normal"]), Spacer(1, 12)]
    doc.build(story)
    return filename
