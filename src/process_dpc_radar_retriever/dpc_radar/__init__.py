from .dpc_radar_retriever import _DPCRadarRetriever

import importlib.util
if importlib.util.find_spec('pygeoapi') is not None:
    from .dpc_radar_retriever_processor import DPCRadarRetrieverProcessor
