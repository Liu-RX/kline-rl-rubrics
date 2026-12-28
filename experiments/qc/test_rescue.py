import sys,tempfile,unittest
from pathlib import Path
from PIL import Image, ImageDraw
from .rescue import diff
from .rescue_code import execute

class Rescue(unittest.TestCase):
    def test_difference(self):
        a=Image.new('RGB',(100,100))
        with tempfile.TemporaryDirectory() as home:
            p=Path(home)
            self.assertEqual(diff(a,a,p,'same'),dict(change=0))
            b=a.copy()
            draw=ImageDraw.Draw(b)
            draw.rectangle((12,10,42,60),fill='white')
            draw.line((60,2,60,99),fill='white')
            self.assertEqual(diff(a,b,p,'crop')['bounds'],(12,10,43,61))
            self.assertTrue((p/'crop-pair.jpg').exists())

    @unittest.skipUnless(sys.platform=='darwin','requires macOS Seatbelt')
    def test_isolation(self):
        self.assertEqual(execute('abc','print(len(html))')['stdout'].strip(),'3')
        for stmt in ['open("/etc/hosts")','open("/tmp/rescue-deny-test","w")','import os;os.fork()']:
            self.assertIn('PermissionError',execute('',stmt)['stdout'])

    def test_oversized(self):
        with self.assertRaises(ValueError):execute('',' '*24001)

    def test_retry_lines(self):
        from json import JSONDecodeError
        from unittest.mock import Mock
        from .rescue_code import request_plan
        ask=Mock(side_effect=[JSONDecodeError('escape','',0),
            {'lines':['if html:', '    print(len(html))'], 'actions':[]}])
        self.assertEqual(request_plan(ask,'',{},[])['python'],'if html:\n    print(len(html))')
