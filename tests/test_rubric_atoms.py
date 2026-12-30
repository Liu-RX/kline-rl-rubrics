import unittest
from kline.generation.rubric_atoms import compile_atoms, grade, scores

class AtomicTests(unittest.TestCase):
    def setUp(self):
        self.office = dict(rubrics_optimized=[dict(type='gated'),dict(type='objective')])
        self.reward = dict(items=[dict(office_index=1,dimension='result')])
        self.rows = [[1,'S1','打开','检查'],[2,'S0','甲','核对甲'],[2,'S1','乙','核对乙']]

    def test_contract(self):
        for bad in (self.rows[1:], self.rows + [self.rows[-1]], self.rows+[[1,'S0','重复门槛','检查']],self.rows[:1]+[[2,'S3','甲','核对']]):
            with self.assertRaises(ValueError):
                compile_atoms(self.office,self.reward,dict(atoms=bad))

    def test_grade(self):
        atoms = compile_atoms(self.office,self.reward,dict(atoms=self.rows))
        self.assertEqual([a['share'] for a in atoms],[1,.5,.5])
        self.assertEqual(atoms[0]['level'],'S0')
        answer = [[1,1,0,'ok'],[2,0,1,'error'],[3,1,0,'ok']]
        def evaluate():
            return grade(lambda *_:dict(rows=answer),'',atoms,{},[])
        results = [dict(a,**v) for a,v in zip(atoms,evaluate())]
        self.assertEqual(scores(results),[50,85,70,50])
        results[2].update(value=0,group=1)
        self.assertEqual(scores(results),[0,85,70,0])
        results[0].update(value=0)
        self.assertEqual(scores(results),[0]*4)
        answer.pop()
        with self.assertRaises(ValueError):
            evaluate()

    def test_partial(self):
        self.assertEqual(scores([dict(value=.5,level='S1',group=1)],95),[95,97,94,80])
