from gi.repository import Gdk, Gtk

STYLE_PRIORITY = Gtk.STYLE_PROVIDER_PRIORITY_USER   # 800: above the theme's gtk.css; key sizes go one higher

CSS = """
window { background: transparent; }
.card { background: rgb(22,22,25); border: 1px solid rgba(255,255,255,0.10); border-radius: 16px; }

/* on-screen keyboard */
.osk { padding: 16px 20px 20px 20px; }
.osk.app { border: 1px solid #4fe0a8; }
.k { min-height: 62px; margin: 3px; border-radius: 9px; padding: 0; font-size: 15pt; font-weight: 600;
     color: #eaeaea; background: rgba(255,255,255,0.075); border: none; box-shadow: none; }
.k:hover { background: rgba(255,255,255,0.16); }
.k.mod { color: #b8c4d6; font-size: 12pt; }
.k.on { background: rgba(255,204,102,0.85); color: #1b1b1b; }
.k.hl { background: #4f7cff; color: white; box-shadow: 0 0 0 2px #9db6ff; }
.k.hl.dim, .osk.app .k.hl { background: rgba(79,124,255,0.35); box-shadow: none; }
.k.pressed { background: #2c4fcc; }
.badge { font-size: 8pt; font-weight: 700; padding: 0 5px; margin: 0 4px 4px 0; border-radius: 6px; }
.k.on .badge { color: #1b1b1b; }
.oskhead { margin: 0 3px 10px 3px; }
.appnote { color: #4fe0a8; font-weight: 700; font-size: 10.5pt; }
.lg { border-radius: 7px; padding: 2px 7px 2px 3px; background: rgba(255,255,255,0.05); }
.lg .gl { padding: 0 5px; }
.lg .gl.face { font-size: 11pt; min-width: 18px; padding: 0 4px; }
.lgt { color: #d6dae2; font-size: 10pt; font-weight: 600; }
.chip { font-size: 9.5pt; font-weight: 700; border-radius: 6px; padding: 1px 8px; }
.chip.layout { color: #1b1b1b; background: #9db6ff; }
.chip.pinned { color: #1b1b1b; background: #ffcc66; }
.modebtn { min-height: 0; padding: 1px 10px; border-radius: 6px; border: none; box-shadow: none;
           font-size: 9.5pt; font-weight: 700; }
.modebtn.auto { color: #1b1b1b; background: #4fe0a8; }
.modebtn.manual { color: #e4e4e4; background: rgba(255,255,255,0.14); }
.modebtn:hover { filter: brightness(1.15); }

/* cheat sheet */
.helpcard { padding: 18px 22px 20px 22px; }
.title { font-weight: 800; font-size: 17pt; color: #f2f2f2; }
.close { min-width: 30px; min-height: 30px; padding: 0; border-radius: 8px;
         background: rgba(255,255,255,0.08); color: #ddd; border: none; box-shadow: none; }
.close:hover { background: #c0392b; color: white; }
.mode { font-size: 10pt; font-weight: 700; border-radius: 7px; padding: 2px 10px; color: #1b1b1b; background: #9db6ff; }
.mode.kb { background: #ffcc66; }
.mode.game { background: #ff7b7b; }
.sub { color: #8a8f98; font-size: 10pt; }
.sect { border-radius: 12px; padding: 12px 14px; background: rgba(255,255,255,0.035);
        border: 1px solid rgba(255,255,255,0.05); }
.sect.active { background: rgba(255,204,102,0.10); border: 1px solid rgba(255,204,102,0.55); }
.sec { font-weight: 800; font-size: 10.5pt; letter-spacing: 1px; color: #aeb4be; }
.sect.active .sec { color: #ffcc66; }
.hold { font-size: 9pt; font-weight: 700; color: #1b1b1b; background: #ffcc66; border-radius: 6px; padding: 1px 7px; }
.val { font-size: 11.5pt; color: #e4e4e4; }

/* toast: top-right popover for mode changes. The lit state takes the mode's colour. */
.toast { padding: 20px 20px 18px 20px; animation: toast-in 140ms ease-out; }
@keyframes toast-in { from { opacity: 0; } to { opacity: 1; } }
.toastlabel { font-size: 8.5pt; font-weight: 800; letter-spacing: 1.5px; color: #6d727b; }
.toasthead { font-size: 15pt; font-weight: 800; color: #f2f2f2; }
.toasthint { font-size: 10pt; color: #8a8f98; }
.switch { background: rgba(255,255,255,0.06); border-radius: 10px; padding: 3px; }
.opt { padding: 6px 14px; border-radius: 8px; font-size: 12pt; font-weight: 700; color: #6d727b; }
.opt.on { color: #141416; }
.toast.desktop .opt.on { background: #4fe0a8; }
.toast.game .opt.on { background: #ff7b7b; }
.toast.keyboard .opt.on { background: #ffcc66; }
.toast.lights .opt.on { background: #9db4ff; }
.toast.mic .opt.on { background: #7fd6a0; }
.countdown, .countdown trough { min-height: 3px; padding: 0; margin: 0; }
.countdown trough { background: rgba(255,255,255,0.06); border: none; border-radius: 2px; }
.countdown progress { min-height: 3px; border: none; border-radius: 2px; background: #8a8f98; }
.toast.desktop .countdown progress { background: #4fe0a8; }
.toast.game .countdown progress { background: #ff7b7b; }
.toast.keyboard .countdown progress { background: #ffcc66; }
.toast.lights .countdown progress { background: #9db4ff; }
.toast.mic .countdown progress { background: #7fd6a0; }

/* controller buttons drawn as keycaps: badges, legend, cheat sheet */
.gl { font-family: monospace; font-size: 10.5pt; font-weight: 700; border-radius: 6px; padding: 1px 7px; min-width: 18px; }
.gl, .badge { background: linear-gradient(to bottom, rgba(255,255,255,0.20), rgba(255,255,255,0.09));
              box-shadow: inset 0 1px rgba(255,255,255,0.18), 0 1px 2px rgba(0,0,0,0.55); }
.gl.face, .badge.face { border-radius: 999px; background: linear-gradient(to bottom, #3a3d45, #24262c); }
.gl.face { font-size: 13pt; padding: 0 5px; min-width: 24px; }
.badge.face { font-size: 9.5pt; padding: 0 5px; }
.g-sh { color: #cfd6e4; }
.g-x { color: #8fb4ff; }
.g-ci { color: #ff7b7b; }
.g-tri { color: #4fe0a8; }
.g-sq { color: #ff9ad5; }
.plus { color: #6d727b; font-size: 10pt; }
"""


def install_styles():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, STYLE_PRIORITY)
