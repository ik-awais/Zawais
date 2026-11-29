#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
# Run the launcher's fast dependency check. If dependencies are present, it
# installs nothing; if missing, it delegates to the distro package manager.
"$APP_DIR/Start-Distribution-System-Linux.sh" --install-only
mkdir -p "$HOME/.local/share/applications"
DESKTOP_FILE="$HOME/.local/share/applications/awais-zain-distribution-system.desktop"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Awais × Zain Distribution System
Comment=Local offline distribution management
Exec="$APP_DIR/Start-Distribution-System-Linux.sh"
Icon=$APP_DIR/distsystem/assets/app_icon.png
Terminal=true
Categories=Office;Finance;
StartupNotify=true
EOF
chmod 644 "$DESKTOP_FILE"
echo "Desktop launcher installed: $DESKTOP_FILE"
echo "You can now launch Awais × Zain Distribution System from your application menu."
