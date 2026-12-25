"""Check the contact-only Some Math component survives website rebuilds."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MathNotebookTests(unittest.TestCase):
    def test_both_contact_pages_include_notebook_without_touching_form(self):
        for prefix in ("", "zh/"):
            with self.subTest(language=prefix or "en"):
                path = ROOT / (prefix + "contact.html")
                source = path.read_text(encoding="utf-8")
                relative = "../" if prefix else ""
                self.assertEqual(source.count('id="math-notebook"'), 1)
                self.assertEqual(source.count(f'{relative}assets/math-notebook.css?v='), 1)
                self.assertEqual(source.count(f'{relative}assets/math-notebook.js?v='), 1)
                self.assertIn(f'{relative}assets/math-notebook/euler.svg', source)
                if '<form class="contact-form"' in source:
                    self.assertIn('data-contact-form', source)
                    self.assertLess(source.index('</form>'), source.index('id="math-notebook"'))
                self.assertRegex(source, r'id="proof-download"[^>]*\bhidden\b')
                self.assertIn('id="proof-board" hidden', source)
                self.assertRegex(source, r'<div class="note-equation" id="note-arena"><button[^>]+id="note-equation"')
                self.assertRegex(source, r'id="note-formula"[^>]*></button><svg[^>]+id="note-launch-guide"')
                title = "一些數學" if prefix else "Some Math"
                self.assertIn(f'id="math-notebook" class="contact-form-shell" aria-label="{title}"', source)
                self.assertRegex(source, rf'id="note-title"[^>]*>{title}</button>')
                for item in ("proof-undo", "proof-pen", "proof-eraser", "proof-prev", "proof-next"):
                    self.assertEqual(source.count(f'id="{item}"'), 1)

    def test_notebook_assets_are_contact_only(self):
        for directory in (ROOT, ROOT / "zh"):
            for name in ("index.html", "cv.html", "publications.html", "activities.html", "teaching.html"):
                self.assertNotIn("math-notebook.js", (directory / name).read_text(encoding="utf-8"))
        self.assertNotIn("math-notebook.js", (ROOT / "admin/index.html").read_text(encoding="utf-8"))

    def test_available_formula_svgs_exist_and_only_selected_formulas_are_loaded(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        sources = re.findall(r'"src":\s*"([^"]+\.svg)"', script)
        self.assertEqual(sources, ["euler.svg", "stuffle.svg", "shuffle.svg", "carlitz-period.svg", "riemann-roch.svg", "class-number.svg", "euler-carlitz-v2.svg", "taelman.svg", "pellarin.svg", "carlitz-logarithm.svg", "anderson-thakur-residue.svg", "papanikolas.svg", "chen-q-shuffle.svg", "thakur-fundamental-v2.svg"])
        for src in sources:
            content = (ROOT / "assets/math-notebook" / src).read_text(encoding="utf-8")
            self.assertIn("<svg", content)
        self.assertNotIn("handwritten", script)
        self.assertIn("Math.random()", script)
        self.assertIn("destination-out", script)
        self.assertIn("application/pdf", script)

    def test_touch_highlight_is_suppressed_on_notebook(self):
        css = (ROOT / "assets/math-notebook.css").read_text(encoding="utf-8")
        self.assertIn("#math-notebook, #math-notebook *{-webkit-tap-highlight-color:transparent;}", css)

    def test_idle_motion_is_scoped_and_respects_accessibility(self):
        css = (ROOT / "assets/math-notebook.css").read_text(encoding="utf-8")
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('prefers-reduced-motion:no-preference', css)
        self.assertIn('#math-notebook:not(.proof-active) .note-equation-target', css)
        self.assertIn('function moveBody(', script)
        self.assertIn('!opened&&!reduced.matches&&driftVisible&&!document.hidden&&formulaHeld===null&&!charge', script)
        self.assertIn('const from=img.getBoundingClientRect(),startingRotation=rotation,startingScale=rotationScale();', script)
        self.assertIn('document.addEventListener("visibilitychange",motionChange)', script)

    def test_proof_entry_animates_rotated_and_scaled_equation(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('function proofEntryFrames(', script)
        self.assertIn('startingWidth=img.offsetWidth*startingScale', script)
        self.assertIn('startingHeight=img.offsetHeight*startingScale', script)
        self.assertIn('rotate("+angle+"rad) scale("+sx+","+sy+")', script)
        self.assertIn('rotate(0rad) scale(1,1)', script)
        self.assertNotIn('Math.abs(startingRotation)<.03', script)
        self.assertIn('proofAnim=board.animate', script)
        self.assertIn('if(proofAnim){proofAnim.cancel();proofAnim=null;}', script)

    def test_blank_arena_swipe_does_not_trigger_proof(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('arena.addEventListener("pointermove"', script)
        self.assertIn('formula.contains(e.target)', script)
        self.assertIn('formula.addEventListener("click"', script)
        self.assertNotIn('arena.addEventListener("click"', script)

    def test_pull_launcher_is_reverse_and_release_only(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('vx=-c.dx/length*power;vy=-c.dy/length*power;', script)
        self.assertIn('window.matchMedia("(min-width: 901px)").matches', script)
        self.assertIn('Math.min(780,60+length*5.1)*(desktop?1.45:1)', script)
        self.assertIn('arena.addEventListener("pointerup",e=>endCharge(e,true))', script)
        self.assertIn('arena.addEventListener("pointercancel",e=>endCharge(e,false))', script)
        self.assertIn('guide.toggleAttribute("hidden",length<6)', script)

    def test_motion_trail_only_appears_at_speed(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        css = (ROOT / "assets/math-notebook.css").read_text(encoding="utf-8")
        self.assertIn('speed<160||opened||charge||turnGesture||reduced.matches', script)
        self.assertIn('trailAges=[24,48,72],trailOpacity=[.085,.045,.018]', script)
        self.assertIn('trailGhosts=Array.from({length:3}', script)
        self.assertIn('trailLayer.setAttribute("aria-hidden","true")', script)
        self.assertIn('driftFrame=0;driftTime=0;clearTrail();clearImpacts();', script)
        self.assertIn('renderTrail(timestamp,Math.hypot(vx,vy))', script)
        self.assertIn('.note-motion-trail[hidden]', css)
        self.assertIn('position:absolute;inset:0;overflow:hidden;pointer-events:none;z-index:0;', css)

    def test_straight_motion_and_rotation_zoom_controls(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('vx*=eased/speed;vy*=eased/speed;', script)
        self.assertNotIn('Math.sin(clock', script)
        self.assertNotIn('(Math.random()-.5)*.38', script)
        self.assertIn('else if(e.button===2&&!turnGesture)', script)
        self.assertIn('touchPoints.size===2&&!turnGesture', script)
        self.assertIn('adjustZoom(t.startZoom*g.distance/t.startDistance)', script)
        self.assertIn('arena.addEventListener("wheel"', script)
        self.assertIn('if(opened||turnGesture||touchRotated', script)
        self.assertIn('rotation=0;spin=0;zoom=1;', script)
        self.assertIn('point.rotation+"rad) scale("+point.scale', script)

    def test_zoom_changes_drift_and_launch_velocity(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('function speedForSize(scale=rotationScale())', script)
        self.assertIn('Math.pow(Math.max(.42,scale),-.65)', script)
        self.assertIn('target=48*speedForSize()', script)
        self.assertIn('(desktop?1.45:1)*speedForSize()', script)
        self.assertIn('const ratio=speedForSize()/before;vx*=ratio;vy*=ratio;', script)

    def test_wall_impact_exchanges_linear_and_angular_momentum(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        self.assertIn('const normalSpeed=vx*nx+vy*ny+spin*lever;', script)
        self.assertIn('spin+impulse*lever/inertia', script)
        self.assertIn('rotation+=spin*step;', script)
        self.assertIn('spin*=Math.exp(-step*1.05)', script)
        self.assertNotIn('rotation=offset*Math.exp', script)
        self.assertNotIn('Math.abs(rotation)<.003', script)

    def test_ripples_are_transient_and_only_on_boundary_contact(self):
        script = (ROOT / "assets/math-notebook.js").read_text(encoding="utf-8")
        css = (ROOT / "assets/math-notebook.css").read_text(encoding="utf-8")
        self.assertIn('showImpact(timestamp,x,y);', script)
        self.assertIn('timestamp-lastImpact<110', script)
        self.assertIn('ring.addEventListener("animationend",()=>ring.remove(),{once:true});', script)
        self.assertIn('impactLayer.setAttribute("aria-hidden","true")', script)
        self.assertIn('@keyframes note-ink-ripple', css)
        self.assertIn('prefers-reduced-motion:reduce){#math-notebook .note-impact-layer{display:none!important;}}', css)

