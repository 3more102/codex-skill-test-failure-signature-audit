import copy
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'.agents/skills/test-failure-signature-audit/scripts/audit.py'
B=json.loads((ROOT/'examples/baseline.json').read_text())
S=json.loads((ROOT/'examples/current-same.json').read_text())
C=json.loads((ROOT/'examples/current-changed.json').read_text())

def e(run,test,kind,sig): return dict(run_id=run,test_id=test,failure_class=kind,signature=sig)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a=Path(self.tmp.name)/'baseline.json'; self.b=self.a.with_name('current.json')
        self.base=copy.deepcopy(B); self.cur=copy.deepcopy(S)

    def run_case(self, code=None, araw=None, braw=None):
        self.a.write_bytes(araw if araw is not None else json.dumps(self.base).encode())
        self.b.write_bytes(braw if braw is not None else json.dumps(self.cur).encode())
        before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.a,self.b)]
        p=subprocess.run([sys.executable,str(CLI),str(self.a),str(self.b)],capture_output=True,text=True,timeout=8)
        if code is not None: self.assertEqual(p.returncode,code,p.stdout+p.stderr)
        self.assertEqual(p.stderr,'')
        self.assertEqual(before,[hashlib.sha256(f.read_bytes()).hexdigest() for f in (self.a,self.b)])
        return json.loads(p.stdout),p.returncode

    def test_same_sets_different_counts(self):
        r,_=self.run_case(0)
        self.assertEqual(r['status'],'SAME_SIGNATURE_AND_TEST_SETS')
        self.assertEqual(r['groups'][0]['baseline']['events'],3)
        self.assertEqual(r['groups'][0]['current']['events'],2)
        self.assertEqual(r['groups'][0]['current']['first_failure_rows'],[2,3])
        self.assertEqual(r['groups'][0]['baseline']['distinct_tests'],2)
        self.assertEqual(r['groups'][0]['baseline']['distinct_runs'],2)

    def test_changed_sample(self):
        self.cur=copy.deepcopy(C)
        r,_=self.run_case(1)
        self.assertEqual((r['newly_observed_signatures'],r['not_observed_current_signatures'],r['signatures_observed_in_both'],r['shared_signatures_with_changed_affected_test_sets']),(1,1,1,1))
        self.assertEqual([g['status'] for g in r['groups']],['observed_in_both','not_observed_current','newly_observed'])
        self.assertEqual((r['groups'][0]['tests_observed_both'],r['groups'][0]['tests_observed_baseline_only'],r['groups'][0]['tests_observed_current_only']),(1,1,1))

    def test_new_only(self):
        self.cur['failures'].append(e('s1','other','assertion','C'))
        r,_=self.run_case(1); self.assertEqual(r['newly_observed_signatures'],1); self.assertEqual(r['not_observed_current_signatures'],0)

    def test_absent_only(self):
        self.cur['failures'].pop(0)
        r,_=self.run_case(1); self.assertEqual(r['not_observed_current_signatures'],1); self.assertEqual(r['newly_observed_signatures'],0)

    def test_changed_affected_sets_only(self):
        self.cur['failures'][1]['test_id']='different'
        r,_=self.run_case(1); self.assertEqual(r['shared_signatures_with_changed_affected_test_sets'],1)
        self.assertEqual((r['newly_observed_signatures'],r['not_observed_current_signatures']),(0,0))

    def test_class_distinguishes_same_signature(self):
        self.cur['failures'][0]['failure_class']='assertion'
        r,_=self.run_case(1); self.assertEqual((r['newly_observed_signatures'],r['not_observed_current_signatures']),(1,1))

    def test_case_sensitive_signature(self):
        self.cur['failures'][0]['signature']='b'
        r,_=self.run_case(1); self.assertEqual(r['newly_observed_signatures'],1)

    def test_test_id_exact_unicode_no_normalization(self):
        self.base['failures'][3]['test_id']='é'
        self.cur['failures'][0]['test_id']='e\u0301'
        r,_=self.run_case(1); self.assertEqual(r['shared_signatures_with_changed_affected_test_sets'],1)

    def test_same_test_multiple_runs_not_duplicate(self):
        self.cur['runs'].append('s2'); self.cur['failures'].append(e('s2','parser-a','assertion','A'))
        r,_=self.run_case(0); self.assertEqual(r['groups'][0]['current']['distinct_tests'],2); self.assertEqual(r['groups'][0]['current']['events'],3)

    def test_same_test_different_signature_across_runs(self):
        self.cur['runs'].append('s2'); self.cur['failures'].append(e('s2','parser-a','exception','B'))
        r,_=self.run_case(1); self.assertEqual(r['cohorts']['current']['distinct_failing_tests'],3)
        self.assertEqual(sum(g['current']['distinct_tests'] for g in r['groups']),4)

    def test_zero_events_both_review(self):
        self.base['failures']=[]; self.cur['failures']=[]
        r,_=self.run_case(3); self.assertEqual(r['status'],'REVIEW_EMPTY')

    def test_zero_current_events_absence_not_fix(self):
        self.cur['failures']=[]
        r,_=self.run_case(1); self.assertEqual(r['not_observed_current_signatures'],2)
        self.assertTrue(all(g['status']=='not_observed_current' for g in r['groups']))

    def test_zero_baseline_events_new(self):
        self.base['failures']=[]
        r,_=self.run_case(1); self.assertEqual(r['newly_observed_signatures'],2)

    def test_witness_bound(self):
        self.base['runs']=[f'b{i}' for i in range(12)]
        self.base['failures']=[e(f'b{i}','parser-a','assertion','A') for i in range(12)]
        r,_=self.run_case(1)
        g=r['groups'][0]['baseline']
        self.assertEqual(g['first_failure_rows'],[1,2,3,4,5]); self.assertEqual(g['witness_rows_omitted'],7)

    def test_distinct_tests_across_groups_total(self):
        self.base['runs'].append('b3')
        self.base['failures'][3].update(test_id='parser-a',run_id='b3')
        r,_=self.run_case(1); self.assertEqual(r['cohorts']['baseline']['distinct_failing_tests'],2)
        self.assertEqual(sum(g['baseline']['distinct_tests'] for g in r['groups']),3)

    def test_disjoint_declared_runs_required(self):
        self.cur['runs'].append('b1'); self.run_case(2)

    def test_context_method_mismatch(self):
        self.cur['context']['signature_method']='manual-v2'; self.run_case(2)

    def test_context_suite_mismatch(self):
        self.cur['context']['suite']='integration'; self.run_case(2)

    def test_context_configuration_mismatch(self):
        self.cur['context']['configuration']='new'; self.run_case(2)

    def test_context_project_mismatch(self):
        self.cur['context']['project']='other'; self.run_case(2)

    def test_unknown_run_rejected(self):
        self.cur['failures'][0]['run_id']='unknown'; self.run_case(2)

    def test_duplicate_run_rejected(self):
        self.cur['runs']*=2; self.run_case(2)

    def test_empty_runs_rejected(self):
        self.cur['runs']=[]; self.run_case(2)

    def test_duplicate_event_same_signature_rejected(self):
        self.cur['failures'].append(self.cur['failures'][0]); self.run_case(2)

    def test_duplicate_run_test_different_signature_rejected(self):
        self.cur['failures'].append(dict(self.cur['failures'][0],signature='other')); self.run_case(2)

    def test_duplicate_run_test_different_class_rejected(self):
        self.cur['failures'].append(dict(self.cur['failures'][0],failure_class='other')); self.run_case(2)

    def test_unknown_schema_rejected(self):
        self.cur['schema']='v2'; self.run_case(2)

    def test_unknown_field_rejected(self):
        self.cur['failures'][0]['message']='text'; self.run_case(2)

    def test_missing_field_rejected(self):
        del self.cur['failures'][0]['signature']; self.run_case(2)

    def test_nonstring_token_rejected(self):
        self.cur['failures'][0]['signature']=123; self.run_case(2)

    def test_empty_token_rejected(self):
        self.cur['failures'][0]['test_id']=''; self.run_case(2)

    def test_unicode_whitespace_rejected(self):
        self.cur['failures'][0]['signature']='a\u00a0b'; self.run_case(2)

    def test_control_rejected(self):
        self.cur['failures'][0]['signature']='a\x01'; self.run_case(2)

    def test_surrogate_rejected(self):
        self.cur['failures'][0]['signature']='\ud800'; self.run_case(2)

    def test_token_length_rejected(self):
        self.cur['failures'][0]['test_id']='a'*301; self.run_case(2)

    def test_run_bound_rejected(self):
        self.cur['runs']=[str(i) for i in range(5001)]; self.run_case(2)

    def test_row_bound_rejected(self):
        self.cur['failures']=[e('s1',f't{i}','assertion','a') for i in range(20001)]; self.run_case(2)

    def test_group_bound_rejected(self):
        self.cur['failures']=[e('s1',f't{i}','assertion',str(i)) for i in range(5001)]; self.run_case(2)

    def test_size_bound_rejected(self):
        self.run_case(2,braw=b' '*4000001)

    def test_bad_utf8(self):
        self.run_case(2,braw=b'\xff')

    def test_bad_json(self):
        self.run_case(2,braw=b'{')

    def test_duplicate_json_field(self):
        self.run_case(2,braw=b'{"schema":"x","schema":"y"}')

    def test_nonfinite_json(self):
        self.run_case(2,braw=b'{"schema":NaN}')

    def test_missing_path(self):
        p=subprocess.run([sys.executable,str(CLI),str(self.a),str(self.b)],capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,2); self.assertNotIn(str(self.a),p.stdout+p.stderr)

    def test_symlink_rejected(self):
        self.a.write_text(json.dumps(self.base)); self.b.symlink_to(self.a)
        p=subprocess.run([sys.executable,str(CLI),str(self.a),str(self.b)],capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,2)

    def test_input_labels_not_emitted(self):
        self.cur=copy.deepcopy(C)
        r,_=self.run_case(1)
        out=json.dumps(r)
        for label in ('parser-a','render-a','manual-v1','fixture','assertion','exception','"A"','"B"','"C"'):
            self.assertNotIn(label,out)

    def test_invalid_no_partial_output(self):
        self.cur['runs']=[]
        r,_=self.run_case(2); self.assertEqual(set(r),{'status','reason'})

    def test_repeat_deterministic(self):
        self.cur=copy.deepcopy(C)
        self.assertEqual(self.run_case(1),self.run_case(1))

    def test_random_against_independent_oracle(self):
        rng=random.Random(1200)
        for trial in range(12):
            self.base['runs']=['b1','b2','b3']; self.cur['runs']=['c1','c2']
            for doc in (self.base,self.cur):
                doc['failures']=[]
                for run in doc['runs']:
                    for j in range(12):
                        if rng.random()<0.4:
                            doc['failures'].append(e(run,f't{j}',rng.choice(['assertion','timeout']),rng.choice(['x','y','z'])))
                rng.shuffle(doc['failures'])
            keys=[]
            for doc in (self.base,self.cur):
                for f in doc['failures']:
                    key=(f['failure_class'],f['signature'])
                    if key not in keys: keys.append(key)
            r,code=self.run_case()
            expected_change=False
            for key,g in zip(keys,r['groups']):
                a=[f for f in self.base['failures'] if (f['failure_class'],f['signature'])==key]
                b=[f for f in self.cur['failures'] if (f['failure_class'],f['signature'])==key]
                at={f['test_id'] for f in a}; bt={f['test_id'] for f in b}
                self.assertEqual(g['baseline']['events'],len(a)); self.assertEqual(g['current']['events'],len(b))
                self.assertEqual(g['tests_observed_both'],len(at&bt)); self.assertEqual(g['tests_observed_baseline_only'],len(at-bt)); self.assertEqual(g['tests_observed_current_only'],len(bt-at))
                expected_change |= not a or not b or at!=bt
            self.assertEqual(code,3 if not keys else int(expected_change))

if __name__=='__main__': unittest.main()
