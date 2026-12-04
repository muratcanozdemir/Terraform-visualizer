"""Sphinx settings. Build with `make docs`."""

project = "Terraform State Visualizer"
author = "Terraform State Visualizer contributors"
extensions = ["myst_parser"]
html_theme = "furo"
html_title = project
html_copy_source = False
html_theme_options = {
    "source_repository": "https://github.com/muratcanozdemir/Terraform-visualizer/",
    "source_branch": "main",
    "source_directory": "docs/",
}
myst_heading_anchors = 3
