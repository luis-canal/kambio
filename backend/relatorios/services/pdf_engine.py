from weasyprint import HTML


def render_pdf(html, *, base_url=None):
	"""Renderiza HTML como bytes PDF usando o motor compartilhado."""
	return HTML(string=html, base_url=base_url).write_pdf()