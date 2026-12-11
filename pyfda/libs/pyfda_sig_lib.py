# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Library with various signal processing related functions
"""
import logging
import time
import numpy as np
import scipy.signal as sig

from pyfda.libs.pyfda_num_lib import iter2ndarray
from pyfda.filterbroker import fb_get, fb_set

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------------------
def impz_len(system: list[np.ndarray], zpk: bool = False, level: float = -40) -> int:
    r"""
    Estimate length of impulse response for FIR and IIR filters.

    Parameters
    ----------
    system: array-like
        The discrete-time system, either specified by its coefficients or its poles
        and zeros.

    zpk: bool
        When False (default), the system is specified by its coefficients.

    level: float
        The relative level in dB to which the impulse response has decayed (relevant
         IIR filters only).

    Returns
    -------
    n_impz: int
        The length of the impulse response.

    Notes
    ------

    For FIR filters, the lenngth of the impulse response is equal to the number
    of filter taps (= filter order + 1).

    For IIR filters, it is only possible to approximate the number of steps until
    the relative level of the impulse response is below the specified `level`.

    The most simple approximation for IIR filters is to only regard the pole :math:`p_{max}`
    nearest to the unit circle. For many real-world filters and systems, this pole
    dominates the transient response ("dominant pole approximation") [JOS_time_constant]_
    with a time constant

    .. math::

        \tau\approx \frac{T_S}{1-\abs{p}_{max}}

    When calculating the number of samples instead of an absolute time, `T_S = 1`.

    The number of samples required to reach `level` in dBs is calculated with

    .. math::

        n_impz \approx -level/20 * \ln(10) \tau

    When poles are specified (`zpk == True`), it is of course easy to find the
    dominant pole. When coefficients of the system are specified, poles can be
    calculated as the roots of the system

    Alternatively, partial fraction expansion (PFE) yields
    poles and residues. These can be used for a more general solution, see
    [dsp_stackexchange_2021]_, [dsp_stackexchange_2022]_.
    """

    if fb_get('ft') == 'iir':
        if zpk:
            p = system[1]
        else:
            _, p, _ = sig.residuez(system[0], system[1], tol=0.001, rtype='avg')
        if max(abs(p)) >= 1:
            logger.warning(
                "Unstable system with one or more poles outside the unit circle!")
            n_impz = 100
        else:
            # only use dominant pole with for calculation and
            # estimate limit when impulse response has dropped to `level`
            n_impz = int(round(abs(level)/20 * np.log(10)  / (1 - max(np.abs(p)))))
    else:
        # FIR: length of impulse response = number of coefficients or order + 1
        if zpk:
            n_impz = len(system[0]) + 1
        else:
            n_impz = len(system[0])
    return n_impz

# --------------------------------------------------------------------------
def zeros_with_val(n_zeros: int, val: float = 1., pos: int = 0) -> np.ndarray:
    """
    Create a 1D array of `n_zeros` zeros and set the element at position `pos` to
    value `val`. Returns `[1. 0, 0, ...] when no argument except the length is given.

    Parameters
    ----------

    n_zeros: int
        number of elements
    val: scalar
        value to be inserted at position `pos` (default: 1)
    pos: int
        Position of `val` to be inserted (default: 0)

    Returns
    -------
    arr: np.ndarray
       Array with zeros except for element at position `pos`
    """
    if pos >= n_zeros or -pos > n_zeros:
        raise IndexError

    a = np.zeros(n_zeros, dtype=type(val))
    a[pos] = val
    return a

# ------------------------------------------------------------------------------
def normalize_zpk_gain(zpk: np.ndarray, h_max_target: float = 1.0) -> np.ndarray:
    """
    Scale the system given in zero, pole, gain form in such a way that the
    maximum of the magnitude response is `h_max_target`.

    Parameters
    ----------
    zpk : np.ndarray
        Zeros, poles and gain of the system. Gain is expected to be a vector with the same length
        as the number of poles and zeros, only the first element is used.
    h_max_target : float
        Target maximum of the magnitude response

    Returns
    -------
    np.ndarray
        Normalized zpk array
    """
    b, a = sig.zpk2tf(zpk[0], zpk[1], zpk[2][0])
    [_, h_w] = sig.freqz(b, a, whole=True)
    h_max = max(abs(h_w))
    if not np.isfinite(h_max) or h_max > 1e4 or h_max < 1e-4:
        h_max = 1.
    zpk[2][0] = h_max_target * zpk[2][0] / h_max  # normalize to `h_max_target`
    return zpk

# ------------------------------------------------------------------------------
def zpk2array(zpk: list) -> np.ndarray  | str:
    """
    Test whether Z = zpk[0] and P = zpk[1] have the same length, if not, equalize
    the lengths by adding zeros.

    Test whether gain = zpk[2] is a scalar or a vector
    and whether it (or the first element of the vector) is != 0. If the gain is 0,
    set gain = 1.

    Finally, convert the gain into an vector with the same length as P and Z and
    return the the three vectors as one array.

    Parameters
    ----------
    zpk :  list, tuple or ndarray
        Zeros, poles and gain of the system

    Returns
    -----
    np.ndarray or str
        zpk as a numpy array or an error string
    """
    try:
        _ = len(zpk)
    except TypeError:
        return "'zpk' is a scalar or 'None'!"

    if isinstance(zpk, list):
        if len(zpk) == 3:  # dimensions are ok, but gain could be empty or zero
            if zpk[2].size == 0 or zpk[2] in {0, None}:
                zpk[2] = [1]
                zpk = normalize_zpk_gain(zpk)
            elif not np.isscalar(zpk[2]) and zpk[2][0] in {0, None}:
                zpk[2][0] = 1
                zpk = normalize_zpk_gain(zpk)

        elif len(zpk) == 2:  # only poles and zeros given:
            zpk.append([1])  # set gain = 1
            zpk = normalize_zpk_gain(zpk)

        elif len(zpk) == 1:  # only zeros given:
            zpk.append([0], [1])  # set pole = 0, gain = 1
            zpk = normalize_zpk_gain(zpk)

        else:
            err = ("'zpk' has unsuitable shape '%s'", np.shape(zpk))
            logger.error(err)
            return err
    else:
        return f"'zpk' has an unsuitable type '{type(zpk)}'"
    return iter2ndarray(zpk)

# ------------------- -----------------------------------------------------------
def angle_zero(X: np.ndarray, n_eps: float = 1e3, wrapped: bool = True) -> np.ndarray:

    """
    Calculate angle of argument `X` when abs(X) > `n_eps` * machine resolution.
    Otherwise, zero is returned.

    Parameters
    ----------
    X : np.ndarray
        Input array
    n_eps : float
        Scaling factor for the machine epsilon
    wrapped : bool
        Whether to wrap the angle (default: True)

    Returns
    -------
    np.ndarray
        Angle of the input array, with zeros where the magnitude of the input is
        below the threshold
    """
    if wrapped:
        return np.angle(np.where((np.abs(X) > n_eps * np.spacing(1)), X, 0))

    return np.unwrap(np.angle(np.where((np.abs(X) > n_eps * np.spacing(1)), X, 0)))


# ------------------------------------------------------------------------------
def div_safe(num: np.ndarray, den: np.ndarray, n_eps: float = 1., i_scale: float = 1.,
             verbose: bool = False) -> np.ndarray:

    """
    Perform elementwise array division after treating singularities, meaning:

    - check whether denominator (`den`) coefficients approach zero
    - check whether numerator (`num`) or denominator coefficients are non-finite, i.e.
      one of `nan`, `ìnf` or `ninf`.

    At each singularity, replace denominator coefficient by `1` and numerator
    coefficient by `0`

    Parameters
    ----------
    num : array_like
        numerator coefficients

    den : array_like
        denominator coefficients

    n_eps : float
        n_eps * machine resolution is the limit for the denominator below which
        the ratio is set to zero. The machine resolution in numpy is given by
        `np.spacing(1)`, the distance to the nearest number which is equivalent
        to matlab's "eps".

    i_scale : float
        The scale for the index `i` for `num, den` for printing the index of
        the singularities.

    verbose : bool, optional
        whether to print warnings about singularities (default: False)

    Returns
    -------
    ratio : array_like
            The ratio of num and den (zero at singularities)

    """
    singular = np.where(~np.isfinite(den) | ~np.isfinite(num) |
                        (abs(den) < n_eps * np.spacing(1)))[0]

    if verbose and np.any(singular):
        logger.warning('div_safe singularity -> setting to 0 at:')
        for i in singular:
            logger.warning("i = %s ", (i * i_scale))

    num[singular] = 0
    den[singular] = 1

    return num / den


# ------------------------------------------------------------------------------
def sos2zpk(sos: np.ndarray | list) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Taken from scipy/signal/filter_design.py - edit to eliminate first
    order section

    Return zeros, poles, and gain of a series of second-order sections

    Parameters
    ----------
    sos : array_like
        Array of second-order filter coefficients, must have shape
        ``(n_sections, 6)``. See `sosfilt` for the SOS filter format
        specification.

    Returns
    -------
    z : ndarray
        Zeros of the transfer function.
    p : ndarray
        Poles of the transfer function.
    k : float
        System gain.

    Notes
    -----
    .. versionadded:: 0.16.0
    """
    sos = np.asarray(sos)
    n_sections = sos.shape[0]
    z = np.empty(n_sections*2, np.complex128)
    p = np.empty(n_sections*2, np.complex128)
    k = 1.
    for section in range(n_sections):
        logger.info(sos[section])
        zpk = sig.tf2zpk(sos[section, :3], sos[section, 3:])
#        if sos[section, 3] == 0: # first order section
        z[2*section:2*(section+1)] = zpk[0]
#        if sos[section, -1] == 0: # first order section
        p[2*section:2*(section+1)] = zpk[1]
        k *= zpk[2]

    return z, p, k


# ------------------------------------------------------------------------------
def validate_sos(sos: np.ndarray, silent: bool = False) -> tuple[np.ndarray, int] | bool:
    """
    Helper to validate a SOS input

    Copied from `scipy.signal._filter_design._validate_sos()`

    Parameters
    ----------
    sos : array_like
        Array of second-order filter coefficients, must have shape
        ``(n_sections, 6)``. See `sosfilt` for the SOS filter format
        specification.

    silent: bool
        If True, suppresses error messages (default: False)

    Returns
    -------
    tuple[np.ndarray, int] | bool
        Validated SOS array and number of sections, or False if invalid and silent is True.

    Raises
    ------
    ValueError
        If the SOS array is not valid and `silent` is False (default).

    """
    sos = np.atleast_2d(sos)
    if sos.ndim != 2:
        if not silent:
            raise ValueError('sos array must be 2D')
        return False
    n_sections, m = sos.shape
    if m != 6:
        if not silent:
            raise ValueError('sos array must be shape (n_sections, 6)')
        return False
    if not (sos[:, 3] == 1).all():
        if not silent:
            raise ValueError('sos[:, 3] should be all ones')
        return False
    return sos, n_sections


# ------------------------------------------------------------------------------
def calc_ssb_spectrum(a_dsb: np.ndarray, mag: bool=False) -> np.ndarray:
    """
    Calculate the single-sideband spectrum from a double-sideband
    spectrum `a_dsb` by doubling the spectrum below f_S/2 (leaving the DC-value
    untouched). This approach is wrong when the spectrum is not symmetric.

    The alternative approach of  adding the mirrored conjugate complex of the
    second half of the spectrum to the first doesn't work, spectra of either
    sine-like or cosine-like signals are cancelled out.

    Hence, the magnitudes of both halves are summed (for `mag=True`), yielding
    the magnitude spectrum.

    When `len_a` = len(a_dsb) is even, a_dsb[len_a//2] represents half the sampling frequency
    and is discarded (Q: also for the power calculation?).

    Parameters
    ----------
    a_dsb : array-like
        double-sided spectrum, usually complex. The sequence is as follows:

        len(a_dsb) = 10:
            [ a_dsb[0], a_dsb[1] ... a_dsb[4], a_dsb[5], a_dsb[-4] ...  a_dsb[-1] ]
        len(a_dsb) = 9:
            [ a_dsb[0], a_dsb[1] ... a_dsb[4], a_dsb[-4] ...  a_dsb[-1] ]
    ->
        len(a_dsb) = 10:
            [a_dsb[0], a_dsb[1] + a_dsb[-1], ... a_dsb[4] + a_dsb[-4], a_dsb[5]]
        len(a_dsb) = 9:
            [a_dsb[0], a_dsb[1] + a_dsb[-1], ... a_dsb[4] + a_dsb[-4]]


    mag : bool
        calculate the magnitude spectrum when True (default: False) by adding the
        magnitudes of negative and positive halfband.

    Returns
    -------
    a_ssb : array-like
        single-sided spectrum with half the number of input values

    """
    len_a = len(a_dsb)

    if mag:
        a_ssb = np.insert(np.abs(a_dsb[1:len_a//2]) + np.abs(a_dsb[-1:(len_a+1)//2:-1]),
                          0, a_dsb[0])
    else:
        a_ssb = np.insert(a_dsb[1:len_a//2] * 2, 0, a_dsb[0])
        # This doesn't work:
        # a_ssb = np.insert(a_dsb[1:len_a//2] + a_dsb[-1:-(len_a//2):-1].conj(),0, a_dsb[0])

    return a_ssb


# ------------------------------------------------------------------------------
def fil_save(arg: np.ndarray, format_in: str, sender: str, convert: bool = True) -> None:
    """
    Save filter design ``arg`` given in the format specified as ``format_in`` in
    the dictionary ``fil_dict``. The format can be either poles / zeros / gain,
    filter coefficients (polynomes) or second-order sections.

    Convert the filter design to the other formats if ``convert`` is True.

    Parameters
    ----------

    arg : ndarray
        The filter design to be saved / converted. It can be in one of the following formats
        given by ``format_in``:

    format_in : string
        Specifies how the filter design in 'arg' is passed:

        :'ba': Coefficient form: Filter coefficients in FIR format (b, one dimensional)
          are automatically converted to IIR format (b, a).
        :'zpk': Zero / pole / gain format:
            - One-dimensional: Only zeroes are specified, poles and gain are created
              automatically.
            - Two-dimensional: All three parts (z, p, k) are given in a 2D array
        :'sos': Second-order sections: The filter design is given as a 2D array with shape
          (n_sections, 6), where each row corresponds to a second-order section
          with the first three columns providing the numerator coefficients and
          the last three providing the denominator coefficients.

    sender : string
        The name of the method that calculated the filter. This name is stored
        in ``fil_dict`` together with ``format_in``.

    convert : boolean
        When ``convert = True``, convert arg to the other formats.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        When ``arg`` is not a numpy array, is empty or a scalar, or when
        the shape of ``arg`` is not suitable for the specified ``format_in``.
    """
    if not isinstance(arg, np.ndarray):
        logger.error(
            "\t'fil_save()': data in '%s' format needs to be a numpy array but is '%s'!",
            format_in, type(arg).__name__)
        raise ValueError

    if arg.size == 0:
        raise ValueError("'fil_save()': data in '%s' format is empty!", format_in)

    if np.isscalar(arg):
        raise ValueError("'fil_save()': data in '%s' format is a scalar!", format_in)

    if format_in == 'sos':
        if np.ndim(arg) != 2 or np.shape(arg)[1] != 6:
            logger.error(
                "\t'fil_save()': 'sos' format must be a two-dim. array with six columns "
                "but has shape '%s'!", np.shape(arg))
            return
        fb_set('sos', arg)
        fb_set('ft', 'iir')

    elif format_in == 'zpk':
        if np.ndim(arg) == 1:
            # one-dim. numpy array (only z) -> FIR, set gain = 1 and p = [0, 0, ...]
            logger.debug("zpk is a one-dim. numpy array with shape '%s'", np.shape(arg))
            z = arg
            p = np.zeros(len(z))
            gain = zeros_with_val(len(z))  # create gain vector [1, 0, 0, ...]
            fb_set('zpk', np.array([z, p, gain]))
            fb_set('ft', 'fir')

        elif np.ndim(arg) == 2:
            logger.debug("zpk is a two-dim. array with shape '%s'", np.shape(arg))
            #  two-dim. numpy array, zpk is already given as [z, p, k]
            if np.shape(arg)[0] != 3:
                raise ValueError(
                    "\t'fil_save()': 'zpk' format must have three rows (z, p, k) but has %s!",
                    np.shape(arg)[0])

            fb_set('zpk', arg)
            if np.any(arg[1]):  # non-zero poles -> IIR
                fb_set('ft', 'iir')
            else:
                fb_set('ft', 'fir')
        else:
            raise ValueError(f"\t'fil_save()': Unknown 'zpk' format '{arg}'!")

    elif format_in == 'ba':
        if np.ndim(arg) == 1:  # arg = [b] -> FIR
            # convert to type array, trim trailing zeros which correspond to
            # (superfluous) highest order polynomial with coefficient 0 as they
            # cause trouble when converting to zpk format
            b = np.trim_zeros(np.asarray(arg))
            a = np.zeros(len(b))
        else:  # arg = [b,a]
            b = arg[0]
            a = arg[1]

        if len(b) < 2:  # no proper coefficients, initialize with a default
            b = np.asarray([1, 0])
        if len(a) < 2:  # no proper coefficients, initialize with a default
            a = np.asarray([1, 0])

        a[0] = 1  # first coefficient of recursive filter parts always = 1

        # Determine whether it's a FIR or IIR filter and store the setting
        # Test whether all elements except the first one are zero
        if not np.any(a[1:]):
            fb_set('ft', 'fir')
        else:
            fb_set('ft', 'iir')

        # equalize if b and a subarrays have different lengths:
        delta_b_a = len(b) - len(a)
        if delta_b_a > 0:  # b is longer than a -> fill up a with zeros
            a = np.append(a, np.zeros(delta_b_a))
        elif delta_b_a < 0:  # a is longer than b -> fill up b with zeros
            if fb_get('ft') == 'iir':
                b = np.append(b, np.zeros(-delta_b_a))  # make filter causal, fill up b with zeros
            else:
                a = a[:delta_b_a]  # FIR, discard last delta_b_a elements of a (only zeros anyway)

        fb_set('n_fil', len(b) - 1)  # correct filter order accordingly
        fb_set('ba', np.asarray([np.array(b, dtype=complex), np.array(a, dtype=complex)]))

    else:
        logger.error("\t'fil_save()':Unknown input format '%s'!", format_in)
        raise ValueError

    fb_set('creator', [format_in, sender])
    fb_set('timestamp', time.time())

    if convert:
        fil_convert(format_in)


# ------------------------------------------------------------------------------
def fil_convert(format_in: str | set[str]) -> None:
    """
    Convert between poles / zeros / gain, filter coefficients (polynomes)
    and second-order sections and store all formats not generated by the filter
    design routine in the central filter dictionary.

    Parameters
    ----------

    format_in :  string or set of strings

         format(s) generated by the filter design routine. Must be one of

         :'sos': a list of second order sections - all other formats can easily
                 be derived from this format
         :'zpk': [z,p,k] where z is the array of zeros, p the array of poles and
             k is a scalar with the gain - the polynomial form can be derived
             from this format quite accurately
         :'ba': [b, a] where b and a are the polynomial coefficients - finding
                   the roots of the a and b polynomes may fail for higher orders

    Returns
    -------
    None

    Exceptions
    ----------
    ValueError for Nan / Inf elements or other unsuitable parameters
    """
    if 'sos' in format_in:
        # check for bad coeffs before converting IIR filt
        # this is the same defn used by scipy (tolerance of 1e-14)
        if fb_get('ft') == 'iir':
            sos = np.absolute(np.asarray(fb_get('sos')))
            n_sections = sos.shape[0]
            for section in range(n_sections):
                b0 = sos[section, 3]  # coeffs of non-recursive section part
                # a = sos[section, 3:]  # coeffs of recursive section part
                if b0 < 1e-14:
                    raise ValueError(
                        "\t'fil_convert()': Bad coefficients, required order N may be too high!\n"
                        "\tTry relaxing the specifications.")

        if 'zpk' not in format_in:
            # sos2zpk returns a tuple of zeros and poles (ndarrays) and gain (a scalar)
            zpk = sig.sos2zpk(fb_get('sos'))
            z = np.asarray(zpk[0])
            p = np.asarray(zpk[1])
            k = zpk[2]
            logger.debug("\nz = %s\n\tp = %s", z, p)
            # try:
            #     # sos2zpk returns a tuple of zeros and poles (ndarrays) and gain (a scalar)
            #     zpk = sig.sos2zpk(fb_get('sos'))
            #     z = np.asarray(zpk[0])
            #     p = np.asarray(zpk[1])
            #     k = zpk[2]
            #     logger.debug("\nz = %s\n\tp = %s", z, p)
            # except Exception as e:
            #     raise ValueError(e)
            # check whether sos conversion has created one or more superfluous
            # pole / zero pairs at the origin and delete them:

            # get two arrays with the indices pointing to z = 0 and p = 0 items (if any)
            # z == 0 and p == 0 yield boolean arrays which cannot be used to delete items
            z_0 = np.where(z == 0)
            p_0 = np.where(p == 0)
            logger.debug("\nz_0 = %s\n\tp_0 = %s\n", z_0, p_0)

            # eliminate pole/zero pairs at the origin:
            num_zp_0 = min(len(z_0), len(p_0))  # number of pole/zero pairs at the origin
            if num_zp_0 > 0:
                logger.info("Removed %s pole / zero pair(s).", num_zp_0)
                z = np.delete(z, z_0[:num_zp_0])
                p = np.delete(p, p_0[:num_zp_0])
                logger.debug("\nz = %s\n\tp = %s", z, p)

            # convert to an array (zeros, poles, gain) where gain is a scalar appended
            # with zeros to the same length as p and z
            zpk_array = np.array([z, p, zeros_with_val(len(z), k)], dtype=complex)
            fb_set('zpk', zpk_array)

        if 'ba' not in format_in:
            fb_set('ba', np.array(sig.sos2tf(fb_get('sos'))))
            # try:
            #     # returns a tuple of lists with shape (L, 5) where L is the number of sections
            #     fb_set('ba', np.array(sig.sos2tf(fb_get('sos'))))
            # except Exception as e:
            #     raise ValueError(e)
            # check whether sos conversion has created additional (superfluous)
            # highest order polynomial with coefficient 0 and delete them (last row)
            if fb_get('ba')[0][-1] == 0 and fb_get('ba')[1][-1] == 0:
                fb_set('ba', np.delete(fb_get('ba'), (-1), axis=1))

    elif 'zpk' in format_in:  # z, p, k have been generated,convert to other formats
        zpk = fb_get('zpk')
        if 'ba' not in format_in:
            fb_set('ba', np.array(sig.zpk2tf(zpk[0], zpk[1], zpk[2][0])))
            # try:
            #     fb_set('ba', np.array(sig.zpk2tf(zpk[0], zpk[1], zpk[2][0])))
            # except Exception as e:
            #     raise ValueError(e)
        if 'sos' not in format_in:
            try:
                if not np.isscalar(zpk[2]):
                    k = zpk[2][0]
                else:
                    k = zpk[2]
                fb_set('sos', np.array(sig.zpk2sos(zpk[0], zpk[1], k)))  # np.ndarray
            except ValueError as e:
                fb_set('sos', np.array([]))
                logger.warning(
                    "Complex-valued coefficients? Could not convert zpk\n%s"
                    "\n\tto SOS.\n\t%s", zpk, e)

    elif 'ba' in format_in:  # arg = [b,a]
        if np.all(np.isfinite(fb_get('ba'))):
            if type(fb_get('ba')) in {list, tuple}:
                logger.warning(
                    "fb_get('ba') is of type '%s', should be ndarray!", type(fb_get('ba')))

            if fb_get('ba')[1][0] != 1:
                logger.error(
                    "The coefficient a[0] = %s needs to be 1, "
                    "expect the unexpected!", fb_get('ba')[1][0])

            # TODO: use mpmath.polyroots() here for higher precision
            # https://mpmath.org/doc/current/calculus/polynomials.html
            # tf2zpk yields (z,p,k) where z and p are ndarrays
            zpk = list(sig.tf2zpk(fb_get('ba')[0], fb_get('ba')[1]))
            if len(zpk[0]) != len(zpk[1]):
                logger.warning("Bad coefficients, some values of b are too close to zero,"
                               "\n\tresults may be inaccurate.")
            zpk_arr = zpk2array(zpk)
            if type(zpk_arr) is not np.ndarray:  # an error has ocurred, error string is returned
                logger.error(zpk_arr)
                return
            fb_set('zpk', zpk_arr)
        else:
            raise ValueError(
                "\t'fil_convert()': Cannot convert coefficients with NaN or Inf elements "
                "to zpk format!")
        try:
            fb_set('sos', sig.tf2sos(fb_get('ba')[0], fb_get('ba')[1]))
        except ValueError:
            fb_set('sos', np.array([]))
            logger.warning("Complex-valued coefficients, could not convert to SOS.")

    else:
        raise ValueError(f"\t'fil_convert()': Unknown input format {format_in:s}")

    # eliminate complex coefficients created by numerical inaccuracies
    # `tol` is specified in multiples of machine eps
    # for complex coefficients, 'if_close' is False and the array remains unchanged
    fb_set('ba', np.real_if_close(fb_get('ba'), tol=100))

    # for poles / zeros the same can happen, only that they *are* usually complex
    # valued and need to be checked / converted individually. Complex numbers with
    # very small imaginary parts cannot be displayed by current numexpr versions
    # TODO:
    # if any(np.is_complex(fb_get('zpk'))):
    #     for c in range[3]:
    #         for r in range(len(fil_dict[0])):
    #             fb_set('zpk')[r][c], np.real_if_close(fb_get('zpk')[r][c]).astype(complex))
