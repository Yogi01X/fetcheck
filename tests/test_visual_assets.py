from pathlib import Path
from xml.etree import ElementTree

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "docs" / "figures"


def test_readme_plot_is_high_resolution():
    with Image.open(FIGURES / "fig_mobility_distortion.png") as image:
        assert image.width >= 2400
        assert image.height >= 900


def test_readme_animations_are_multi_frame():
    for name in ("anim_rc_sweep.gif", "zhang_measured_transfer.gif"):
        with Image.open(FIGURES / name) as image:
            assert image.n_frames > 1


def test_readme_workflow_is_static_and_high_resolution():
    with Image.open(FIGURES / "mobility_extraction_workflow.png") as image:
        assert image.n_frames == 1
        assert min(image.size) >= 4000


def test_schematic_keeps_editable_svg_text():
    root = ElementTree.parse(FIGURES / "fig_device_schematic.svg").getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    assert root.findall(".//svg:text", namespace)


def test_workflow_keeps_the_steps_as_editable_svg_text():
    root = ElementTree.parse(FIGURES / "mobility_extraction_workflow.svg").getroot()
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    text = " ".join("".join(node.itertext()) for node in root.findall(".//svg:text", namespace))
    assert "Semilog transfer curve" in text
    assert "Convert slope to mobility" in text
    assert "Four-probe mobility" in text
