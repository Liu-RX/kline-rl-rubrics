import re
import tempfile
import unittest
from pathlib import Path
from .browser_cli import BIN
from .tools import Tools


@unittest.skipUnless(BIN.exists(),'install agent-browser first')
class SharedSession(unittest.TestCase):
    def test_bidirectional(self):
        with tempfile.TemporaryDirectory() as d:
            page=Path(d)/'test.html'
            page.write_text('<button onclick="this.innerText=123">open</button>')
            t=Tools(page,None,None,Path(d))
            try:
                def call(tool,**args):
                    t.call(dict(tool=tool,**args))
                    entry=t.log[-1]
                    self.assertNotIn('error',entry)
                    return entry['result']
                snap=call('snapshot')
                ref=re.search('ref=(e[0-9]+)',snap['snapshot'])[1]
                self.assertGreater(call('locate_ref',ref=ref)['width'],0)
                call('hover_ref',ref=ref)
                call('click_ref',ref=ref)
                self.assertIn('123',call('view')['after'])
                self.assertTrue(call('diff_snapshot')['changed'])
                call('snapshot')
                call('reset')
                self.assertIn('open',call('diff_snapshot')['diff'])
            finally:
                t.close()
