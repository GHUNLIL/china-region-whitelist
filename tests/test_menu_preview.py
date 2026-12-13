import os
import pty
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MenuTests(unittest.TestCase):
    def test_pages_keep_selection(self):
        script = r"""
source ./install.sh
visual_read_key() { local k; IFS= read -r k; printf '%s' "$k"; }
opts=()
for i in {1..37}; do opts+=("entry-$i" "$i"); done
visual_multi_select test 0 1 "${opts[@]}"
printf '%s' "${VISUAL_SELECTED_VALUES[*]}"
"""
        p = subprocess.run(['bash','-c',script], cwd=ROOT, input='n\n \np\n\n',
                           capture_output=True,text=True,check=True)
        self.assertEqual(p.stdout, '1 17')
        self.assertNotIn('entry-37', p.stderr)
        self.assertIn('entry-17', p.stderr)

    def test_terminal_preview_only(self):
        script = """source ./install.sh
cn_render_apply_commands() { printf '%s\\n' FIRST SECOND; }
preview_rules
"""
        master, slave = pty.openpty()
        try:
            subprocess.run(['bash','-c',script],cwd=ROOT,stdout=slave,stderr=subprocess.PIPE,check=True)
            text=os.read(master,2048).decode()
            self.assertIn('2 行',text)
            self.assertNotIn('FIRST',text)
        finally:
            os.close(master)
            os.close(slave)
        text=subprocess.check_output(['bash','-c',script],cwd=ROOT,text=True,stderr=subprocess.PIPE)
        self.assertEqual(text,'FIRST\nSECOND\n')
