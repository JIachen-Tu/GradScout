"""Offline demonstration: deliberately fictional university and synthetic evidence."""
from .models import Program
from .agent import Agent

PROGRAM=Program('Example University (fictional)','MS Computer Science','Fall 2027','example.edu')
URL='https://example.edu/fictional/admissions'
PAGE='''SYNTHETIC DEMO — NOT REAL ADMISSIONS INFORMATION.
Example University MS Computer Science — Fall 2027 admissions.
Applications for Fall 2027 close on January 15, 2027.
GRE scores are not required for Fall 2027 MS Computer Science applicants.
The Fall 2027 application fee is USD 80 for all applicants.
The MS Computer Science is a coursework-based master’s degree for Fall 2027.
English proficiency is required for applicants who do not qualify for an exemption.
'''
class DemoWeb:
    def search(self,query,domain): return [{'url':URL,'title':'Fictional example admissions','content':'Synthetic demonstration source.'}]
    def read(self,url): return {'url':url,'raw_content':PAGE}
class DemoLLM:
    def extract_findings(self,system,data):
        rows=[
            {'field':'deadline','value':'2027-01-15','evidence':'Applications for Fall 2027 close on January 15, 2027.'},
            {'field':'gre','value':'Not required','evidence':'GRE scores are not required for Fall 2027 MS Computer Science applicants.'},
            {'field':'fee','value':'USD 80 for all applicants','evidence':'The Fall 2027 application fee is USD 80 for all applicants.'},
            {'field':'degree_type','value':'Coursework-based master’s','evidence':'The MS Computer Science is a coursework-based master’s degree for Fall 2027.'},
            {'field':'english','value':'Required unless exempt','evidence':'English proficiency is required for applicants who do not qualify for an exemption.'}]
        return [r for r in rows if r['field'] in data['fields'] and r['evidence'] in data['page_context']]
def demo(callback=None): return Agent(DemoLLM(),DemoWeb(),callback).run(PROGRAM,'demo')
