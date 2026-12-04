"""Start the classroom app with SQLite and persisted local configuration."""
import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
env_file = root / '.env'
if not env_file.exists():
    env_file.write_text('JWT_SECRET=' + secrets.token_urlsafe(48) + '\nMODEL_PROVIDER=mock\nSIMULATE_PROVIDERS=true\nALLOW_REAL_EMERGENCY_CALLS=false\nENABLE_GLOBAL_DEMO_TOOLS=false\nSEED_DEMO_DATA=true\n', encoding='utf-8')
os.environ.setdefault('DATABASE_URL', 'sqlite+aiosqlite:///./maganty_local.db')
# Fill a blank secret in a copied example while preserving all other settings.
if env_file.exists():
    lines = env_file.read_text(encoding='utf-8').splitlines()
    if any(line.strip() == 'JWT_SECRET=' for line in lines):
        lines = [('JWT_SECRET=' + secrets.token_urlsafe(48)) if line.strip() == 'JWT_SECRET=' else line for line in lines]
        env_file.write_text('\n'.join(lines) + '\n', encoding='utf-8')
# The classroom launcher always prevents real outgoing messages and calls.
os.environ['SIMULATE_PROVIDERS'] = 'true'
os.environ['ALLOW_REAL_EMERGENCY_CALLS'] = 'false'
os.environ['ENABLE_GLOBAL_DEMO_TOOLS'] = 'false'
if __name__ == '__main__':
    import uvicorn
    print('\nOpen MAGANTY at http://127.0.0.1:8000\nKeep this window open. Press Ctrl+C to stop.\n')
    uvicorn.run('app.main:app', host='127.0.0.1', port=8000)
