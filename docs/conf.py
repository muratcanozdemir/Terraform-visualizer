"""Sphinx settings. Build with `make docs`."""

project = "Terraform State Visualizer"
author = "Terraform State Visualizer contributors"
extensions = ["myst_parser"]
html_theme = "furo"
# Shared look for all project sites.
html_css_files = [
    "https://muratcanozdemir.github.io/theme/v1/fonts.css",
    "https://muratcanozdemir.github.io/theme/v1/bar.css",
]
html_js_files = ["https://muratcanozdemir.github.io/theme/v1/bar.js"]
_fonts = {
    "font-stack": '"IBM Plex Sans", system-ui, sans-serif',
    "color-brand-primary": "oklch(52% 0.19 258)",
    "color-brand-content": "oklch(52% 0.19 258)",
}
html_title = project
html_copy_source = False
html_theme_options = {
    "source_repository": "https://github.com/muratcanozdemir/Terraform-visualizer/",
    "source_branch": "main",
    "source_directory": "docs/",
    "light_css_variables": _fonts,
}
myst_heading_anchors = 3
