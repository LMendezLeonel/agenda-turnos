import sys
from pathlib import Path

# Permite `import agenda` corriendo pytest desde la raíz del proyecto.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
