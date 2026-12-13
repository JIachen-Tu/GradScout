from dotenv import load_dotenv
import os
load_dotenv()
def env(name,default=''): return os.getenv(name,default)
