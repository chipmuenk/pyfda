# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Fixpoint class for calculating direct-form DF1 IIR filter using pyfixp routines
"""
import logging

import numpy as np

from pyfda.filterbroker import fb_get, fb_set, get_fx
import pyfda.libs.pyfda_fix_lib as fx

logger = logging.getLogger(__name__)


# =============================================================================
class IIRDF1Pyfixp():
    """
    Construct fixed point object with parameter dict `p`

    Usage:
    ------
    filt = IIR_DF1(p) # Instantiate fixpoint filter object with parameter dict

    Parameters
    ----------
    p : dict
        Dictionary with quantizer settings with a.o. the following key: value pairs:

        - 'q_c_b', value: dict with quantizer settings for transversal coefficients

        - 'QCA', value: dict with quantizer settings for recursive coefficients

        - 'q_acc', value: dict with accumulator quantizer settings

        - 'q_mul', value: dict with partial product quantizer settings
            currently unused, created from a copy of the q_acc dict
    """
    def __init__(self, p):
        self.p = p

        # create various quantizers and initialize / reset them
        self.q_a = fx.Fixed(self.p['QCA'])  # recursive coeffs
        self.q_c_b = fx.Fixed(self.p['q_c_b'])  # transversal coeffs.
        self.q_mul_a = fx.Fixed(self.p['q_acc'].copy())  # partial products a y
        self.q_mul_b = fx.Fixed(self.p['q_acc'].copy())  # partial products b x
        self.q_mul = fx.Fixed(self.p['q_acc'].copy())  # partial products
        self.quant_acc = fx.Fixed(self.p['q_acc'])  # accumulator
        self.q_o = fx.Fixed(self.p['q_o'])  # output

        self.init(p)
        logger.info("Instantiated fx filter")

    # ---------------------------------------------------------
    def init(self, p, zi_b: np.ndarray = None, zi_a: np.ndarray = None) -> None:
        """
        Initialize filter with parameter dict `p` by initialising all registers
        and quantizers.
        This needs to be done every time quantizers or coefficients are updated.

        Parameters
        ----------
        p : dict
            dictionary with coefficients and quantizer settings (see docstring of
            `__init__()` for details)

        zi_b : array-like
            Initialize `fil_len = len(b) = len(a)` filter registers. Strictly speaking,
             `zi_b[0]` is not a register but the current input value.
            When `len(zi_b) != len(b)`, truncate or fill up with zeros.
            When `zi_b == None`, all registers are filled with zeros.

        zi_a : array-like
            Initialize `fil_len = len(b) - 1` filter registers. Strictly speaking,
             `zi_b[0]` is not a register but the current input value.
            When `len(zi_b) != len(b) - 1`, truncate or fill up with zeros.
            When `zi_b == None`, all registers are filled with zeros.
            When `len(b) != len(a)` throw an error

        Returns
        -------
        None.
        """
        # Do not initialize filter unless fixpoint mode is active
        if not get_fx():
            return

        self.p = p  # update parameter dictionary with coefficients etc.

        # update the quantizers
        self.q_a.set_qdict(self.p['QCA'])  # recursive coeffs (a)
        self.q_c_b.set_qdict(self.p['q_c_b'])  # transversal b coeffs (b)
        self.quant_acc.set_qdict(self.p['q_acc'])  # accumulator
        self.q_o.set_qdict(self.p['q_o'])  # output

        # Quantizer dict for partial products yq * aq
        dw_a = int(np.ceil(np.log2(len(self.p['QCA']))))  # word growth
        # word format for sum of partial products a_i * y_i
        self.q_mul_a.set_qdict(
            {'wi': self.p['q_o']['wi'] + self.p['QCA']['wi'] + dw_a,
             'wf': self.p['q_o']['wf'] + self.p['QCA']['wf']})

        # Quantizer dict for partial products xq * bq
        dw_b = int(np.ceil(np.log2(len(self.p['q_c_b']))))  # word growth
        # word format for sum of partial products b_i * x_i
        self.q_mul_b.set_qdict(
            {'wi': self.p['q_i']['wi'] + self.p['q_c_b']['wi'] + dw_b,
             'wf': self.p['q_i']['wf'] + self.p['q_c_b']['wf']})

        # Quantize coefficients and store them in local attributes
        # This also resets the overflow counters.
        self.a_q = fx.quant_coeffs(fb_get('ba', 1), self.q_a, recursive=True)
        self.b_q = fx.quant_coeffs(fb_get('ba', 0), self.q_c_b)

        if np.iscomplexobj(self.a_q):
            self.a_q = self.a_q.real
            logger.warning(
                "Complex fixpoint coefficients a_q are not supported, casting to real.")
        if np.iscomplexobj(self.b_q):
            self.b_q = self.b_q.real
            logger.warning(
                "Complex fixpoint coefficients b_q are not supported, casting to real.")

        self.fil_len = max(len(self.b_q), len(self.a_q))  # filter length = number of taps

        self.reset() # reset overflow counters (except coeffs) and registers

        # Initialize filter memory with passed values zi_b, zi_a
        if zi_b is not None:
            if len(zi_b) == self.fil_len - 1:
                self.zi_b = zi_b
            elif len(zi_b) < self.fil_len - 1:  # fill up with zeros
                self.zi_b = np.concatenate((zi_b, np.zeros(self.fil_len - 1 - len(zi_b))))
            else:  # truncate
                self.zi_b = zi_b[:self.fil_len - 1]

        if zi_a is not None:
            if len(zi_a) == self.fil_len - 1:   # use zi_a as it is
                self.zi_a = zi_a
            else:
                logger.warning(
                    "Length of register a differs from filter length, %d != %d\n", len(zi_a), self.fil_len - 1,
                    "\tinitializing register a with zeros.")
                self.zi_a = np.zeros(self.fil_len - 1)

    # ---------------------------------------------------------
    def reset(self) -> None:
        """
        Reset registers and overflow counters of quantizers
        (except for coefficient quant.)
        """
        self.q_mul_a.reset_n()
        self.q_mul_b.reset_n()
        self.quant_acc.reset_n()
        self.q_o.reset_n()
        self.zi_a = np.zeros(self.fil_len - 1)
        self.zi_b = np.zeros(self.fil_len - 1)

    # ---------------------------------------------------------
    def fxfilter(self, x: np.ndarray = None,
                 zi_b: np.ndarray = None, zi_a: np.ndarray = None) -> np.ndarray:
        """
        Calculate quantized IIR filter (direct form 1) response via difference equation
        with quantized coefficient values `self.a_q` and `self.b_q` and quantized
        arithmetics.

        Registers can be initialized by passing `zi_a` and `zi_b`.

        Calculate response by:
        - append new stimuli `x` to transversal register state `self.zi_b`

        - slide a window with length `len(b)` over `self.zi_b`, starting at position `k`
          and multiply it with the coefficients `b`, yielding the partial products x*b
          TODO: Doing this for the last len(x) terms should be enough
        - do the same `self.zi_a` and coefficients `a`, yielding partial products y*a
        - quantize the partial products x*b and y*a, yielding xb_q and x_aq
        - accumulate the quantized partial products and quantize result as `y_q[k]`
        - insert last output `y_q[k]` into the recursive register `self.zi_a`

          TODO: complex inputs?

        Parameters
        ----------

        x : array of float or float or None
            input value(s) scaled and quantized according to the setting of `p['q_i']`
            - When x is a scalar, calculate impulse response with the
                amplitude defined by the scalar.
            - When `x == None`, calculate impulse response with amplitude = 1.

        zi_b : array-like
             initial conditions for transversal registers; when `zi_b == None`,
             register contents from last run are used.

        zi_a : array-like
             initial conditions for recursive registers; when `zi_a == None`,
             register contents from last run are used.

        Returns
        -------

        yq : ndarray
            The quantized input value(s) as an ndarray of np.float64
            and the same shape as `x` resp. `b` or `a`(impulse response).

        zi_b : ndarray
            The content of the `fil_len-1` transversal state registers with the
            last `fil_len-1` input values

        zi_a : ndarray
            The content of the `fil_len-1` recursive state registers with the
            last `fil_len-1` output values
        """
        qfrmt = fb_get('qfrmt')

        # if initial conditions `zi_a` or `zi_b` have been given, use them:
        if zi_b is not None:
            if len(zi_b) == self.fil_len - 1:   # use zi_b as it is
                self.zi_b = zi_b
            elif len(zi_b) < self.fil_len - 1:  # append zeros
                self.zi_b = np.concatenate((zi_b, np.zeros(self.fil_len - 1 - len(zi_b))))
            else:                         # truncate zi_b
                self.zi_b = zi_b[:self.fil_len - 1]
                logger.warning("len(zi_b) > len(coeff) - 1, zi_b was truncated")

        if zi_a is not None:
            if len(zi_a) == self.fil_len - 1:   # use zi_a as it is
                self.zi_a = zi_a
            elif len(zi_a) < self.fil_len - 1:  # append zeros
                self.zi_a = np.concatenate((zi_a, np.zeros(self.fil_len - 1 - len(zi_a))))
            else:                         # truncate zi_b
                self.zi_a = zi_a[:self.fil_len - 1]
                logger.warning("len(zi_a) > len(coeff) - 1, zi_a was truncated")

        # initialize quantized partial products and output arrays
        y_q = xb_q = np.zeros(len(x))
        ya_q = np.zeros(self.fil_len - 1)

        self.zi_b = np.concatenate((self.zi_b, x))

        # logger.warning(f"a_q = \n{self.a_q}\nb_q = \n{self.b_q}\nx= {x}\n")

        for k in range(len(x)):
            # calculate partial products xb_q and ya_q at time k and quantize them
            # with q_mul_b resp. q_mul_a:
            xb_q = self.q_mul_b.fixp(self.zi_b[k:k + len(self.b_q)] * self.b_q,
                                     in_frmt=qfrmt, out_frmt=qfrmt)

            # append a zero to ya_q to equalize length of xb_q and ya_q
            ya_q = np.append(self.q_mul_a.fixp(self.zi_a * self.a_q[1:],
                                               in_frmt=qfrmt, out_frmt=qfrmt),
                                               0)

            # - shift right recursive state (output) register
            # - accumulate partial products `xb_q` and `ya_q`, requantize the results
            #   to accumulator word formats `quant_acc` and calculate the difference
            # - requantize the result to output word format `q_o`
            # - insert last accumulator value quantized to output format into recursive
            #   (output) state register
            self.zi_a[1:] = self.zi_a[:-1]
            y_q[k] = self.q_o.requant(
                (self.quant_acc.requant(np.sum(xb_q), self.q_mul_b)
                - self.quant_acc.requant(np.sum(ya_q), self.q_mul_a)),
                                self.quant_acc)
            self.zi_a[0] = y_q[k]

        self.zi_b = self.zi_b[-(self.fil_len-1):]  # store last fil_len-1 inputs (registers)

        # Overflows in q_mul are added to overflows in quant_acc, then q_mul is reset
        if self.quant_acc.n_over > 0 or self.q_mul_a.n_over > 0 or self.q_mul_b.n_over > 0:
            logger.warning("Overflows: N_Acc = %d, N_Mul_a = %d, N_Mul_b = %d.",
                           self.quant_acc.n_over, self.q_mul_a.n_over, self.q_mul_b.n_over)
        self.quant_acc.n_over += self.q_mul_a.n_over + self.q_mul_b.n_over
        self.q_mul_a.reset_n()
        self.q_mul_b.reset_n()

        return y_q[:len(x)], self.zi_b, self.zi_a


# ------------------------------------------------------------------------------
if __name__ == '__main__':
    # Run widget standalone with
    # `python -m pyfda.fixpoint_widgets.iir_df1.iir_df1_pyfixp`
    fb_set('ba', np.array([[1.1, 2.2, 3.3, 2, 1], [1, 0, 0, 0, 0.81]]))
    print(fb_get('ba'))
    p = {'q_c_b': {'wi': 0, 'wf': 5, 'w_a_m': 'a',
                'ovfl': 'wrap', 'quant': 'floor', 'n_over': 0},
        'QCA': {'wi': 1, 'wf': 5, 'w_a_m': 'a',
                'ovfl': 'wrap', 'quant': 'floor', 'n_over': 0},
         'q_acc': {'wi': 4, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'},
         'q_i': {'wi': 2, 'wf': 3, 'ovfl': 'sat', 'quant': 'round'},
         'q_o': {'wi': 5, 'wf': 3, 'ovfl': 'wrap', 'quant': 'round'}
         }


    for frmt in ['qint', 'qfrac']:
        print(f"\nFormat = '{frmt}'")
        fb_set('qfrmt', frmt)  # enable fixpoint mode
        dut = IIRDF1Pyfixp(p)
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
