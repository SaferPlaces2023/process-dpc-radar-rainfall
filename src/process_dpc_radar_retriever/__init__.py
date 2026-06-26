from dotenv import load_dotenv
load_dotenv()

from .dpc_radar import _DPCRadarRetriever
import importlib.util
if importlib.util.find_spec('pygeoapi') is not None:
    from .dpc_radar import DPCRadarRetrieverProcessor

from .main import run_dpc_radar_retriever
from .utils.strings import parse_event
