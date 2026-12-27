# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Amaranth fixpoint class for simulating direct-form DF1 FIR filter and generating Verilog
implementations.
"""
# from functools import reduce
import logging
# from operator import add

import numpy as np

from amaranth.back import verilog
from amaranth.sim import Simulator, Tick

from pyfda.filterbroker import get_fx, fb_get, fb_set
# from pyfda.libs.pyfda_text_lib import pprint_log
import pyfda.libs.pyfda_fix_lib as fx
import pyfda.fixpoint_widgets.fir_df.fir_df_amaranth_mod as mod

logger = logging.getLogger(__name__)


# =============================================================================
class FIRDFAmaranth():
    """
    A synthesizable direct form FIR filter

    Construct fixed point object with parameter dict `p`

    Usage:
    ------
    filt = FIR_DF(p) # Instantiate fixpoint filter object with parameter dict

    Parameters
    ----------
    p : dict
        Dictionary with coefficients and quantizer settings with a.o.
        the following key : value pairs:

        - 'q_c_b', value: array of coefficients as floats, scaled as `WI:WF`

        - 'q_acc', value: dict with quantizer settings for the accumulator

        - 'q_mul', value: dict with quantizer settings for the partial products
           optional, 'quant' and 'sat' are both set to 'none' if there is none
    """
    def __init__(self, p: dict):

        self.CODE_EXPORT = {
            'Verilog':
                {'method_name': 'to_verilog',
                 'suffix':'.v',
                 'tooltip': 'Generate Verilog code for the filter'}
        }
        self.p = p  # parameter dictionary with coefficients etc.
        self.q_c_b = fx.Fixed(self.p['q_c_b'])  # transversal coeffs
        # self.q_mul = fx.Fixed(self.p['q_acc'].copy())  # partial products
        # self.quant_acc = fx.Fixed(self.p['q_acc'])  # accumulator
        self.q_o = fx.Fixed(self.p['q_o'])  # output
        self.fil_init(p)
        logger.info("Instantiated fx filter '%s'", self.__class__.__name__)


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
        # Do not initialize filter unless fixpoint mode is active
        if not get_fx():
            return

        b_q = fx.quant_coeffs(fb_get('ba', 0), self.q_c_b, out_frmt="qint")
        self.fil_len = len(b_q)

        self.reset()

        # Unpack p and coeff. dict in new dict without modifying p
        d = {**p, **{'ba': b_q}}  # unpack p and coeff. dict in new dict without
        # d = p | {'ba': b_q}  # python 3.9+ only
        self.mod = mod.FIRDFAmaranthMod(d)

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

        self.sim = Simulator(self.mod)
        # with Simulator(m) as sim:
        self.sim.add_clock(1/48000)

        # TODO:
        # see https://github.com/RobertBaruch/amaranth-tutorial/blob/main/7_simulating.md
        # - provide run control outside fxfilter using
        #   Processes may be passive or active. When an active process runs out of things
        #   to tell the simulator to do, it asks the simulator to finish. In effect, it
        #   controls the endpoint of the simulator. The simulation ends when all active
        #   processes are done. A passive process, on the other hand, doesn't ask the
        #   simulator to finish.
        #   By default, processes added with add_process and add_sync_process are active.
        #   A process can change its mode using `yield Active()`` or `yield Passive()`.

    # ---------------------------------------------------------
    def process(self):
        """
        Amaranth process, apply stimuli via input `mod.i` from list `self.input`
        and collect filter outputs from `mod.o` in list `self.output`
        """
        self.output = []
        # self.ovfl_acc = []
        for i in self.input:
            yield self.mod.i.eq(int(i))
            yield Tick()
            self.output.append((yield self.mod.o))
            # self.ovfl_acc.append((yield self.mod.ovfl_acc_o))

    # ---------------------------------------------------------
    def reset(self):
        """
        Reset register and overflow counters of quantizers
        (but don't reset coefficient quantizers)
        """
        self.q_o.reset_n()
        self.zi = np.zeros(self.fil_len - 1)

    # ---------------------------------------------------------
    def fxfilter(self, x: np.ndarray = None, zi: np.ndarray = None) -> np.ndarray:
        """
        Calculate FIR filter (direct form) response via difference equation with
        quantization. Registers can be initialized with `zi`.

        Parameters
        ----------
        x : array of float or float or None
            input value(s) scaled and quantized according to the setting of `p['q_i']`
            and fb_get('qfrmt')
            - When x is a scalar, calculate impulse response with the
                amplitude defined by the scalar.
            - When `x == None`, calculate impulse response with amplitude = 1.

        zi : array-like
             initial conditions for filter memory; when `zi == None`, register contents
             from last run are used.

        Returns
        -------
        yq : ndarray
            The quantized input value(s) as an ndarray of np.float64
            and the same shape as `x` resp. `b` (impulse response).
        """

        # -------------------------
        if zi is not None:
            if len(zi) == self.fil_len - 1:   # use zi as it is
                self.zi = zi
            elif len(zi) < self.fil_len - 1:  # append zeros
                self.zi = np.concatenate((zi, np.zeros(self.fil_len - 1 - len(zi))))
            else:                       # truncate zi
                self.zi = zi[:self.fil_len - 1]
                logger.warning("len(zi) > len(b) - 1, zi was truncated")

        # store last L-1 inputs (i.e. the L-1 registers)
        self.zi = np.concatenate((self.zi, x))[-(self.fil_len-1):]

        # Calculate response by:
        # - append new stimuli `x` to register state `self.zi`
        # - slide a window with length `len(b)` over `self.zi`, starting at position `k`
        #   and multiply it with the coefficients `b`, yielding the partial products x*b
        #   TODO: Doing this for the last len(x) terms should be enough
        # - quantize the partial products x*b, yielding xb_q
        # - accumulate the quantized partial products and quantize result, yielding y_q[k]

        # convert stimulus to integer
        if fb_get('qfrmt') == 'qfrac':
            self.input = x * (1 << self.p['q_i']['wf'])
        else:
            self.input = x
        # logger.warning(f"stim = {self.input}")
        self.sim.add_process(self.process)
        self.sim.run()

        # Currently doesn't work, output signal is quantized afterwards, resetting 'n_over'
        # fb_set('fxq', 'q_o', 'n_over', 13)  # doesn't work, output signal is quantized

        # logger.warning("y = %s", self.q_o.fixp(
        #                self.output, in_frmt='qint', out_frmt=fb_get('qfrmt')))
        # N_ovfl_acc = sum(self.ovfl_acc)
        # logger.error(f"N_ovfl_acc = {self.ovfl_acc}")
        return self.q_o.fixp(self.output, in_frmt='qint', out_frmt=fb_get('qfrmt')), self.zi

# ------------------------------------------------------------------------------
    def to_verilog(self, **kwargs):
        """
        Convert the Amaranth description to Verilog
        """
        return verilog.convert(self.mod,
                               ports=[self.mod.i, self.mod.o],
                               **kwargs)

# ------------------------------------------------------------------------------
if __name__ == '__main__':
    # Run widget standalone with
    # `python -m pyfda.fixpoint_widgets.fir_df.fir_df_amaranth`
    # `python -m pyfda.fixpoint_widgets.fir_df.fir_df_amaranth.FIRDFAmaranthMod`

    fb_set('qfrmt', 'qint')  # set fixpoint mode

    p = {'q_c_b': {'wi': 2, 'wf': 5, 'w_a_m': 'a',
                'ovfl': 'wrap', 'quant': 'floor', 'n_over': 0},
         'q_acc': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'},
         'q_i': {'wi': 2, 'wf': 3, 'ovfl': 'sat', 'quant': 'round'},
         'q_o': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'}
         }

    q_c_b = fx.Fixed(p['q_c_b'])  # quantizer for transversal coeffs
    b_q = fx.quant_coeffs([1, 2, 3, 2, 1], q_c_b, out_frmt="qint")
    q_i = fx.Fixed(p['q_i'])
    q_o = fx.Fixed(p['q_o'])

    p.update({'ba': b_q})

    dut = FIRDFAmaranth(p)
    print(dut.fxfilter(q_i.fixp(np.ones(20), out_frmt='qint')))
    print(dut.fxfilter(q_i.fixp(np.zeros(20), out_frmt='qint')))
