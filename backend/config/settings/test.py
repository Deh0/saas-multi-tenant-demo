from decouple import Config, RepositoryEnv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env_path = BASE_DIR / ".env.test"
config = Config(RepositoryEnv(env_path))