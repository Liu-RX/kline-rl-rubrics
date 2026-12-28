import json,unittest
from .numeric_check import accounts

class Numeric(unittest.TestCase):
    def test_precision_and_failure(self):
        a=dict(metric='mean',date='period',unit='CNY',basis='mean',inputs='close[0:20]',computed=1.2349,shown='1.23')
        result=dict(exit=0,stdout='AUDIT '+json.dumps(a)+'\nAUDIT '+json.dumps(dict(a,computed=1.236))+'\nAUDIT {}')
        self.assertEqual([x['mismatch'] for x in accounts(result)],[False,True])
        self.assertEqual(accounts(dict(result,exit=1)),[])
        for change in [dict(basis=''),dict(shown=1.23),dict(computed='NaN'),dict(shown='-Infinity')]:
            self.assertFalse(accounts(dict(exit=0,stdout='AUDIT '+json.dumps(dict(a,**change)))))
