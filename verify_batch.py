import unittest,sys
if __name__=='__main__':
    suite=unittest.TestSuite()
    for path,pattern in [('tests','test_validation*.py'),('risk_lab','test_router.py')]:
        suite.addTests(unittest.TestLoader().discover(path,pattern))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): sys.exit(1)
    import runpy
    runpy.run_module('validation_batch_demo',run_name='__main__')
