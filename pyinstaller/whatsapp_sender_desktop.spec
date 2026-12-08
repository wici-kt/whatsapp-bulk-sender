from pathlib import Path
import sys

packaging = Path(SPECPATH)
root = packaging.parent
qt = root / "qt-app"

analysis = Analysis(
    [str(qt / "app" / "main.py")],
    pathex=[str(root), str(qt)],
    datas=[(str(qt / "app" / "qml"), "app/qml")],
    runtime_hooks=[str(packaging / "desktop_runtime.py"), str(packaging / "windowed_stdio.py")],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="WhatsAppSenderDesktop",
    console=False,
    upx=False,
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="WhatsAppSenderDesktop", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="WhatsApp Sender.app",
        bundle_identifier="com.wici.whatsapp-sender",
        info_plist={"CFBundleDisplayName": "WhatsApp Sender"},
    )
