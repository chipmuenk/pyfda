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
import logging

import numpy as np

from pyfda.filterbroker import get_fx, fb_get, fb_set
# from pyfda.libs.pyfda_text_lib import pprint_log
import pyfda.libs.pyfda_fix_lib as fx

logger = logging.getLogger(__name__)


# =============================================================================
class FIRDFPyfixp():
    """
    Construct fixed point object with parameter dict `p`

    Usage:
    ------
    filt = FIR_DF(p) # Instantiate fixpoint filter object with parameter dict

    Parameters
    ----------
    p : dict
        Dictionary with coefficients and quantizer settings with a.o.
        the following keys : values

        - 'b', value: array of coefficients as floats, scaled as `WI:WF`

        - 'q_acc', value: dict with quantizer settings for the accumulator

        - 'q_mul', value: dict with quantizer settings for the partial products
           optional, 'quant' and 'sat' are both set to 'none' if there is none
    """
    def __init__(self, p):
        self.p = p

        # create various quantizers and initialize / reset them
        self.q_b = fx.Fixed(self.p['q_c_b'])  # transversal coeffs
        self.q_mul = fx.Fixed(self.p['q_acc'].copy())  # partial products
        self.quant_acc = fx.Fixed(self.p['q_acc'])  # accumulator
        self.q_o = fx.Fixed(self.p['q_o'])  # output

        self.init(p)
        logger.info("Instantiated fx filter")

    # ---------------------------------------------------------
    def init(self, p, zi: np.ndarray = None) -> None:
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

        self.p = p  # parameter dictionary with coefficients etc.

        q_mul = p['q_acc'].copy()

        # update the quantizers
        self.q_b.set_qdict(self.p['q_c_b'])  # transversal coeffs.s
        self.q_mul.set_qdict(q_mul)  # partial products
        self.quant_acc.set_qdict(self.p['q_acc'])  # accumulator
        self.q_o.set_qdict(self.p['q_o'])  # output

        # Quantize coefficients and store them in local attributes
        # This also resets the overflow counters.
        self.b_q = fx.quant_coeffs(fb_get('ba')[0], self.q_b)

        self.fil_len = len(self.b_q)  # filter length = number of taps

        self.reset() # reset overflow counters (except coeffs) and registers

        # Initialize filter memory with passed values zi and fill up with zeros
        # or truncate to filter length L
        if zi is not None:
            if len(zi) == self.fil_len - 1:
                self.zi = zi
            elif len(zi) < self.fil_len - 1:
                self.zi = np.concatenate((zi, np.zeros(self.fil_len - 1 - len(zi))))
            else:
                self.zi = zi[:self.fil_len - 1]

    # ---------------------------------------------------------
    def reset(self) -> None:
        """
        Reset register and overflow counters of quantizers
        (but don't reset coefficient quantizers)
        """
        self.q_mul.reset_n()
        self.quant_acc.reset_n()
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
        if zi:
            if len(zi) == self.fil_len - 1:   # use zi as it is
                self.zi = zi
            elif len(zi) < self.fil_len - 1:  # append zeros
                self.zi = np.concatenate((zi, np.zeros(self.fil_len - 1 - len(zi))))
            else:                       # truncate zi
                self.zi = zi[:self.fil_len - 1]
                logger.warning("len(zi) > len(b) - 1, zi was truncated")

        # initialize quantized partial products and output arrays
        y_q = xb_q = np.zeros(len(x))

        # Calculate response by:
        # - append new stimuli `x` to register state `self.zi`
        # - slide a window with length `len(b)` over `self.zi`, starting at position `k`
        #   and multiply it with the coefficients `b`, yielding the partial products x*b
        #   TODO: Doing this for the last len(x) terms should be enough
        # - quantize the partial products x*b, yielding xb_q
        # - accumulate the quantized partial products and quantize result, yielding y_q[k]

        self.zi = np.concatenate((self.zi, x))

        for k in range(len(x)):
            # partial products xb_q at time k, quantized with q_mul:
            xb_q = self.q_mul.fixp(self.zi[k:k + self.fil_len] * self.b_q,
                                   in_frmt=fb_get('qfrmt'), out_frmt=fb_get('qfrmt'))
            # accumulate x_bq to get accu[k]
            y_q[k] = self.quant_acc.fixp(np.sum(xb_q), in_frmt=fb_get('qfrmt'),
                                     out_frmt=fb_get('qfrmt'))

        self.zi = self.zi[-(self.fil_len-1):]  # store last L-1 inputs (i.e. the L-1 registers)

        # Overflows in q_mul are added to overflows in quant_acc, then q_mul is reset
        if self.quant_acc.q_dict['n_over'] > 0 or self.q_mul.q_dict['n_over'] > 0:
            logger.warning("Overflows: N_Acc = %d, N_Mul = %d",
                           self.quant_acc.q_dict['n_over'], self.q_mul.q_dict['n_over'])

        self.quant_acc.q_dict['n_over'] = self.quant_acc.q_dict['n_over'] + self.q_mul.q_dict['n_over']
        self.q_mul.reset_n()

        return self.q_o.requant(y_q[:len(x)], self.quant_acc), self.zi


# ------------------------------------------------------------------------------
if __name__ == '__main__':
    # Run widget standalone with
    # `python -m pyfda.fixpoint_widgets.fir_df.fir_df_pyfixp`

    fb_set('ba', np.array([1.1, 2.2, 3.3, 2, 1], []))  # example coefficients
    p = {'q_c_b': {'wi': 2, 'wf': 5, 'w_a_m': 'a',
                'ovfl': 'wrap', 'quant': 'floor', 'n_over': 0},
         'q_acc': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'},
         'q_i': {'wi': 2, 'wf': 3, 'ovfl': 'sat', 'quant': 'round'},
         'q_o': {'wi': 6, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'}
         }
    for frmt in ['qint', 'qfrac']:
        print(f"\nFormat = '{frmt}'")
        fb_set('qfrmt', frmt)  # enable fixpoint mode
        dut = FIRDFPyfixp(p)
        print("Filter fixpoint response / state variables for input = np.ones(7):")
        x = np.ones(7)
        y = dut.fxfilter(x=x)
        # if dut.q_i.n_over != 0:
        #    print(f"n_over(q_i) = {dut.q_i.n_over}")
        if dut.q_o.n_over != 0:
            print(f"n_over(q_o) = {dut.q_o.n_over}")
        if dut.q_mul.n_over != 0:
            print(f"n_over(q_mul) = {dut.q_mul.n_over}")
        print(y)
        print("... followed by x = np.zeros(5):")
        y = dut.fxfilter(x=np.zeros(5))
        print(y)
