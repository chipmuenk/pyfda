# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Fixpoint class for calculating direct-form DF1 FIR filter using pyfixp routines
"""
from functools import reduce
import logging
from operator import add

import numpy as np

# from amaranth.back import verilog
from amaranth import Signal, signed, Elaboratable, Module
from amaranth.sim import Simulator, Tick  # , Delay, Settle

from pyfda.filterbroker import set_fx
# from pyfda.libs.pyfda_text_lib import pprint_log
import pyfda.libs.pyfda_fix_lib as fx
from pyfda.libs.pyfda_fix_lib_amaranth import requant

logger = logging.getLogger(__name__)

class FIRDFAmaranthMod(Elaboratable):
    """
    A synthesizable Amaranth FIR filter in Direct Form.

    Construct fixed point object with parameter dict `p`

    Usage:
    ------
    filt = FIR_DF(p) # Instantiate fixpoint filter object with parameter dict

    Parameters
    ----------
    p : dict
        Dictionary with coefficients and quantizer settings with a.o.
        the following keys : values

        - 'q_c_b', value: array of coefficients as floats, scaled as `WI:WF`

        - 'q_acc', value: dict with quantizer settings for the accumulator

        - 'q_mul', value: dict with quantizer settings for the partial products
           optional, 'quant' and 'sat' are both set to 'none' if there is none
    """
    def __init__(self, p):
        self.fil_init(p)

    # ---------------------------------------------------------
    def fil_init(self, p: dict, zi: np.ndarray = None) -> None:
        """
        Initialize filter with parameter dict `p` by initialising all registers
        and quantizers.
        This needs to be done every time quantizers or coefficients are updated.

        Parameters
        ----------
        p : dict
            dictionary with coefficients and quantizer settings (see docstring of
            `__init__()` for details)

        zi : array-like
            Initialize `L = len(b)` filter registers. Strictly speaking, `zi[0]` is
            not a register but the current input value.
            When `len(zi) != len(b)`, truncate or fill up with zeros.
            When `zi == None`, all registers are filled with zeros.

        Returns
        -------
        None.
        """
        self.p = p  # parameter dictionary with coefficients etc.

        # update the quantizers from the dictionary
        self.b_q = p['ba']
        # logger.warning(f"b_q = {self.b_q}")
        self.fil_len = len(self.b_q)  # filter length = number of coefficients / taps
        delta_w = int(np.ceil(np.log2(self.fil_len)))  # word growth

        # Accumulator settings
        # self.quant_acc = fx.Fixed(p['q_acc'])  # accumulator
        self.w_acc = self.p['q_acc']['wi'] + self.p['q_acc']['wf'] + 1  # total accu word length

        # Partial products: use accumulator settings and update word length
        # to sum of coefficient and input word lengths
        self.q_mul = fx.Fixed(p['q_acc'].copy())  # partial products
        self.q_mul.set_qdict({'wi': self.p['q_i']['wi'] + self.p['q_c_b']['wi'] + delta_w,
             'wf': self.p['q_i']['wf'] + self.p['q_c_b']['wf']})
        self.w_mul = self.q_mul.q_dict['wi'] + self.q_mul.q_dict['wf'] + 1
        # self.w_mul = 1 + delta_w + self.p['q_i']['wi'] + self.p['q_c_b']['wi']\
        #    + self.p['q_i']['wf'] + self.p['q_c_b']['wf']

        # Input and output signal are quantized in FIR_DF_Amaranth()

        self.reset() # reset overflow counters (except coeffs) and registers

        # Initialize filter memory with passed values zi and fill up with zeros
        # or truncate to filter length
        ######  NOT IMPLEMENTED YET - Amaranth remembers state variables between sims?
        if zi is not None:
            if len(zi) == self.fil_len - 1:
                self.zi = zi
            elif len(zi) < self.fil_len - 1:
                self.zi = np.concatenate((zi, np.zeros(self.fil_len - 1 - len(zi))))
            else:
                self.zi = zi[:self.fil_len - 1]

        # ------------- Define I/Os for amaranth module ---------------------------
        self.WI = p['q_i']['wi'] + p['q_i']['wf'] + 1  # total input word length
        self.WO = p['q_o']['wi'] + p['q_o']['wf'] + 1  # total output word length
        self.i = Signal(signed(self.WI))  # input signal
        self.o = Signal(signed(self.WO))  # output signal
        # self.ovfl_acc_o = Signal()  # requantization overflow bit accumulator
        # self.ovfl_out_o = Signal()  # requantization overflow bit output

    # ---------------------------------------------------------
    def reset(self):
        """
        Reset register and overflow counters of quantizers
        (but don't reset coefficient quantizers)
        """
        self.q_mul.reset_n()
        # self.quant_acc.reset_n()
        # self.q_o.reset_n()
        self.zi = np.zeros(self.fil_len - 1)

    # ---------------------------------------------------------
    def elaborate(self, platform) -> Module:
        """
        `platform` normally specifies FPGA platform, not needed here.
        """
        m = Module()  # instantiate a module
        ###
        muls = [0] * len(self.b_q)

        src = self.i  # first register is connected to input signal

        i = 0
        for b_q in self.b_q:
            sreg = Signal(signed(self.WI))  # create chain of registers
            m.d.sync += sreg.eq(src)        # with input word length
            src = sreg
            # TODO: keep old data sreg to allow frame based processing (requiring reset)?
            muls[i] = int(b_q) * sreg
            i += 1

        sum_full = Signal(signed(self.w_mul))  # sum of all multiplication products with
        m.d.sync += sum_full.eq(reduce(add, muls))  # full product wordlength

        # requantize from full partial product wordlength to accumulator format
        sum_accu = Signal(signed(self.w_acc))
        m.d.comb += sum_accu.eq(requant(m, sum_full, self.q_mul.q_dict, self.p['q_acc'])[0])
        # m.d.comb += self.ovfl_acc_o.eq(requant(m, sum_full, self.q_mul.q_dict, self.p['q_acc'])[1])

        # requantize from accumulator format to output width
        m.d.comb += self.o.eq(requant(m, sum_accu, self.p['q_acc'], self.p['q_o'])[0])
        # m.d.comb += self.ovfl_out_o.eq(requant(m, sum_accu, self.p['q_acc'], self.p['q_o'])[1])

        return m   # return result as list of integers


# ------------------------------------------------------------------------------
if __name__ == '__main__':
    # Run widget standalone with `python -m pyfda.fixpoint_widgets.fir_df.fir_df_amaranth_mod`

    # https://www.heise.de/hintergrund/async-await-in-Python-Nebenlaeufigkeit-leicht-gemacht-6193925.html
    # https://amaranth-lang.org/docs/amaranth/latest/simulator.html

    set_fx(True)  # enable fixpoint mode

    p = {'q_c_b': {'wi': 2, 'wf': 5, 'w_a_m': 'a',
                'ovfl': 'wrap', 'quant': 'floor', 'n_over': 0},
         'q_acc': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'},
         'q_i': {'wi': 2, 'wf': 3, 'ovfl': 'sat', 'quant': 'round'},
         'q_o': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'}
         }

    q_c_b = fx.Fixed(p['q_c_b'])  # quantizer for transversal coeffs
    b_q = fx.quant_coeffs([1, 2, 3, 2, 1], q_c_b, out_frmt="qint")
    p.update({'ba': b_q})

    q_i = fx.Fixed(p['q_i'])
    q_o = fx.Fixed(p['q_o'])

    dut = FIRDFAmaranthMod(p)

    def process():
        # input = stimulus
        output = []
        for i in stimulus:
            yield dut.i.eq(int(i))
            yield Tick()
            output.append((yield dut.o))
        logger.warning("in: %s", stimulus)
        logger.warning("out: %s", output)

    sim = Simulator(dut)
    # with Simulator(m) as sim:
    sim.add_clock(1/48000)


    stimulus = q_i.fixp(np.ones(20), out_frmt='qint')
    sim.add_process(process)
    # sim.run()
    # This remembers sreg from last run!
    stimulus = np.zeros(20)  # this overwrites previous stimulus
    sim.add_process(process)
    sim.run()
