from gradscout.models import Program
from gradscout.scope import classify,page_scope,policy_host_hint,wrong_delivery
P=Program('Columbia','MS Computer Science','Fall 2027','columbia.edu')
ONLINE='https://engineering.columbia.edu/computer-science-natural-language-processing-ms-online'
FAQ='https://www.engineering.columbia.edu/admissions-aid/graduate-admissions/admissions-faqs'
def test_online_excluded():
    assert classify(P,ONLINE,'Computer Science MS Online')[0]=='excluded'
    assert wrong_delivery(P,'The online program requires GRE scores.')
def test_explicit_online_allowed():
    p=Program('Columbia','Online MS Computer Science','Fall 2027','columbia.edu')
    assert classify(p,ONLINE,'Computer Science MS Online')[0]=='department'
def test_engineering_faq():
    assert page_scope(P,FAQ,'Admissions FAQs','Columbia Engineering Graduate Admissions\nApplication fee for graduate applicants.')[0]=='central'
    assert policy_host_hint(P,FAQ,'Admissions FAQs')=='engineering.columbia.edu'
def test_wrong_school():
    url='https://www.gsas.columbia.edu/content/frequently-asked-questions'
    assert classify(P,url,'Graduate Admissions FAQ')[0]=='excluded'
    assert policy_host_hint(P,url,'Graduate Admissions FAQ') is None
