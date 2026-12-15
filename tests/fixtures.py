from reportlab.pdfgen.canvas import Canvas
from docx import Document
from pathlib import Path
from textwrap import wrap
s=Path('demo/resume.txt').read_text()
doc=Document()
doc.add_paragraph(s)
doc.save('demo/resume.docx')
c=Canvas('demo/resume.pdf')
for i,line in enumerate(wrap(s,76)):c.drawString(40,760-i*20,line)
c.save()
