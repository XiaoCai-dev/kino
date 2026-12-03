from typing import Dict,Any,List
from abc import abstractmethod


class Agent_Base:
    def __init__(self,llm,tools):
        self.llm = llm
        self.tools = tools
        self.history = []

    @abstractmethod
    def run(self,messages:List[Dict[str,Any]],max_steps:int = 3):
        pass

    def _execute_response(self,text:str):
        pass

    def _parse_output(self,question:str):
        pass
