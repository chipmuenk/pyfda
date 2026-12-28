# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Test suite for fir_df
"""

import unittest
import numpy as np

from pyfda.filterbroker import fb_set, fb_get
from pyfda.libs import pyfda_fix_lib as fx
from pyfda.fixpoint_widgets.fir_df.fir_df_pyfixp import FIRDFPyfixp


class TestSequenceFunctions(unittest.TestCase):

    def setUp(self):
        q_dict = {'wi':0, 'wf':3, 'ovfl':'sat', 'quant':'round'}
        fb_set('qfrmt', 'qfrac')
        fb_set('fx_base', 'dec')  # set to fractional format
        self.my_q = fx.Fixed(q_dict) # instantiate fixpoint object with settings above

        self.y_list = [-1.1, -1.0, -0.5, 0, 0.5, 0.9, 0.99, 1.0, 1.1]
        # list with some invalid strings
        self.y_list_invalid = ['1.1.1', 'xxx', '123', '1.23', '', 1.23j + 3.21, '3.21 + 1.23 j']

        self.dut = FIRDFPyfixp

#
#    def test_shuffle(self):
#        # make sure the shuffled sequence does not lose any elements
#        random.shuffle(self.seq)
#        self.seq.sort()
#        self.assertEqual(self.seq, range(10))
#
#    def test_choice(self):
#        element = random.choice(self.seq)
#        self.assertTrue(element in self.seq)
#
#    def test_sample(self):
#        self.assertRaises(ValueError, random.sample, self.seq, 20)
#        for element in random.sample(self.seq, 5):
#            self.assertTrue(element in self.seq)
    def test_write_q_dict(self):
        """
        Check whether parameters are written correctly to the fixpoint instance
        """
        fb_set({'qfrmt':'qfrac', 'fx_base':'hex'})  # set to fractional hex format
        q_dict = {'wi':7, 'wf':3, 'ovfl':'none', 'quant':'fix'}
        self.my_q.update_qdict(q_dict)
        # self.assertEqual(q_dict, self.my_q.q_obj)

        self.my_q.update_qdict({'wi': 12})
        self.assertEqual(12, self.my_q.q_dict['wi'])
        self.assertEqual('hex', fb_get('fx_base'))

    def test_fix_no_ovfl(self):
        """
        Test the actual fixpoint quantization without saturation / wrap-around. The 'fx_base'
        keyword is not regarded here.
        """
        # return fixpoint numbers as float (no saturation, no quantization)
        fb_set('qfrmt', 'qfrac')
        fb_set('fx_base', 'dec')  # set to fractional dec format
        q_dict = {'wi':0, 'wf':3, 'ovfl':'none', 'quant':'none'}
        self.my_q.update_qdict(q_dict)
        # test handling of invalid inputs - scalar inputs
        yq_list = list(map(self.my_q.fixp, self.y_list_invalid))
        yq_list_goal = [0, 0, 123.0, 1.23, 0, 3.21 + 1.23j, 3.21 + 1.23j]
        self.assertEqual(yq_list, yq_list_goal)
        # same in vector format
        yq_list = list(self.my_q.fixp(self.y_list_invalid))
        yq_list_goal = [0, 0, 123.0, 1.23, 0, 3.21 + 1.23j, 3.21 + 1.23j]
        self.assertListEqual(yq_list, yq_list_goal)

        # return fixpoint numbers as float (no saturation, no quantization)
        # use global list
        yq_list = list(self.my_q.fixp(self.y_list))
        yq_list_goal = self.y_list
        self.assertEqual(yq_list, yq_list_goal)

        # test scaling with QI and qint
        fb_set('qfrmt', 'qint')  # set to integer format
        q_dict = {'wi': 1}
        self.my_q.update_qdict(q_dict)
        yq_list = list(self.my_q.fixp(self.y_list))
        self.assertEqual(yq_list, yq_list_goal)

        # return fixpoint numbers as float (rounding)
        q_dict = {'quant':'round'}
        self.my_q.update_qdict(q_dict)
        yq_list = list(self.my_q.fixp(self.y_list))
        yq_list_goal = [-1.125, -1.0, -0.5, 0, 0.5, 0.875, 1.0, 1.0, 1.125]
        self.assertEqual(yq_list, yq_list_goal)

        # return fixpoint numbers as integer (rounding), overflow 'none'
        fb_set('qfrmt', 'qint')  # set to integer format
        q_dict = {'wi':3, 'wf':3, 'ovfl':'none', 'quant':'round'}
        self.my_q.update_qdict(q_dict)
        yq_list = list(self.my_q.fixp(self.y_list))
        yq_list_goal = [-9, -8, -4, 0, 4, 7, 8, 8, 9]
        self.assertEqual(yq_list, yq_list_goal)

    def test_fix_ovfl(self):
        """
        Test the actual fixpoint quantization with saturation / wrap-around.
        The 'fx_base' keyword is not regarded here.
        """
        # wrap around behaviour with 'fix' quantization; fractional representation
        fb_set({'qfrmt': 'qfrac', 'fx_base': 'dec'})  # set to fractional dec. format
        q_dict = {'wi':0, 'wf':2, 'ovfl':'wrap', 'quant':'fix'}
        self.my_q.update_qdict(q_dict)
        yq_list = list(self.my_q.fixp(self.y_list))
        yq_list_goal = [-1.0, -1.0, -0.5, 0.0, 0.5, 0.75, 0.75, -1.0, -1.0]
        self.assertEqual(yq_list, yq_list_goal)

if __name__=='__main__':
    unittest.main()

# run tests with python -m pyfda.tests.test_pyfda_fir_df
