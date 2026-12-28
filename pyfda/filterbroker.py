# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

# Replace fb.fil[0]['some_key'] with fb_get('some_key') with the regular expression
#   fb.fil\[0\]\['([\s\S\r]*?)'\] -> fb_get('$1')

"""
Dynamic parameters and settings are exchanged via the dictionaries in this file.
Importing ``filterbroker.py`` runs the module once, defining all module variables
which have a global scope like class variables.

The entries in the global dict `_fil[0]` contain the current filter design parameters, they
can be accessed and modified via the getter and setter `fb_get()` and `fb_set()`.

The entries in this file are only used as initial / default entries and to
demonstrate the structure of the global dicts and lists.
These initial values are also handy for module-level testing where some useful
setting of the variables is required.

Attributes
----------


Notes
-----

Alternative approaches for data persistence could be the packages `shelve` or pickleshare
More info on data persistence and storing / accessing global variables:

* http://stackoverflow.com/questions/13034496/using-global-variables-between-files-in-python
* http://stackoverflow.com/questions/1977362/how-to-create-module-wide-variables-in-python
* http://pymotw.com/2/articles/data_persistence.html
* http://stackoverflow.com/questions/9058305/getting-attributes-of-a-class
* http://stackoverflow.com/questions/2447353/getattr-on-a-module
"""
import copy
import logging
from typing import Iterable

import numpy as np
from pyfda.libs.compat import pyqtSignal, QObject

from pyfda.libs.pyfda_num_lib import iter2ndarray
from pyfda.libs.pyfda_qt_lib import emit
# from pyfda.libs.pyfda_text_lib import pprint_log

from pyfda.filter_storage import fil_ref

logger = logging.getLogger(__name__)

UNDO_LEN = 20  # depth of circular undo buffer

# _fil[i] can always be assigned to, _fil = ... needs a global statement
_fil = [copy.deepcopy(fil_ref) for _ in range(10)]

# create empty lists with length 10 for undo memory
_fil_undo = [None] * UNDO_LEN

# -----------------------------------------------------------------------
def fil_copy(src: str = "ref", dest: str = "all") -> None:
    """
    Copy `'src'` filter to `'dest'` filter where:
    - `'src'` can be  the reference filter ("ref") or _fil[0] ... _fil[9] ("0" ... "9")
    - `'dest'` can be all filters ("all") or _fil[0] ... _fil[9] ("0" ... "9")
    Other source or target destinations give an error.
    """

    # for f in _fil:
    #   f = copy.deepcopy(fil_ref)
    #
    # does not work because the loop variable is a local variable that gets bound to
    # _fil[0] ... _fil[10] in turn. The deepcopy operation rebinds local name f to a brand
    # new dict, the container _fil stays untouched.
    #
    # _fil = [copy.deepcopy(fil_ref)] * 10
    #
    # repeats the same object reference 10 times - all slots point to the same dict!
    #
    # The code below indexes the list container _fil itself, the list is mutated in place.
    # Calling deepcopy() once per iteration produces 10 independent copies.

    # copy the reference filter to all filters
    if dest == "all":
        for i, _ in enumerate(_fil):
            _fil[i] = copy.deepcopy(fil_ref)
        return

    targ_idx = int(dest)

    # copy the reference filter to the selected slot
    if src == "ref":
        _fil[targ_idx] = copy.deepcopy(fil_ref)
        return

    # copy the selected filter to the selected slot
    src_idx = int(src)
    _fil[targ_idx] = _fil[src_idx]
    return

# -----------------------------------------------------------------------
def fil_info(idx: int) -> str:
    """
    Return filter info string
    """
    return _fil[idx]['info']

# =============================================================================
def _print_dict(keys_tuple: tuple, top_dict_str = "") -> str:
    """
    Print a string representation for a nested dictionary, defined by the list
    or tuple of strings `keys_tuple`. This is used to issue meaningful error messages.

    Parameters
    ----------
    keys_tuple : tuple
        Tuple of keys to create representation of the nested dictionary.
    top_dict_str : str
        The top-level dictionary as a string to use for printing, set to e.g.
        "_fil[0]" for more verbose messages.

    Returns
    -------
    str
        The string representation of the (nested) dictionary.

    Example
    -------
    keys_tuple = ('fxq', 'q_c_a', 'wf') returns "_fil[0]['fxq']['q_c_a']['wf']"

    """
    if not keys_tuple or not isinstance(keys_tuple, tuple):
        raise KeyError("Need a non-empty tuple of keys for printing the dictionary!")

    dict_str = top_dict_str
    if len(keys_tuple) == 1:  # only one level dictionary with keys_tuple[0]
        dict_str += '[' + keys_tuple[0] + ']'
    else:
        for k in keys_tuple:
            dict_str += '[' + k + ']'
    return dict_str


# -------------------------
def _traverse_dict(keys_tuple: tuple, fil_dict: dict) -> dict:
    """
    Use the tuple of strings `keys_tuple` to traverse the (nested) dict `fil_dict`
    and return the addressed subdictionary.

    In order to set the value of the returned dict, use the key for the lowest
    nesting level on the returned dict `d`, i.e. `d[keys_tuple[-1]] = arg` .

    Parameters
    ----------
    keys_tuple : tuple
        Tuple of keys to traverse the nested dictionary.

    fil_dict : dict
        The dictionary to traverse.

    Returns
    -------
    dict
        A copy of the the traversed dictionary at the specified (usually lowest) level.

    Raises
    ------
    KeyError
        If a key does not exist in the dictionary or is not of type string
    TypeError
        If a key does not point to another dictionary
    """
    if not keys_tuple:
        raise KeyError("Tuple of keys was empty!")

    d = fil_dict
    for k in keys_tuple[:-1]:  # Traverse all keys except the last one
        if k not in d or not isinstance(k, str):
            raise KeyError(f"Key '{k}' not found or is not a dictionary!")
        if not isinstance(d[k], dict):
            raise TypeError(f"Key '{k}' points to '{d[k]}' which is not a dict!")
        d = d[k]
    return d

# -------------------------
def get_fx() -> bool:
    """
    Check if a fixpoint mode is active globally by checking the current

    Returns
    -------
    bool
        True if qfrmt is one of the fixpoint formats 'qint' or 'qfrac'
        False if qfrmt is one of the floating point formats 'float32' or 'float64'

    Raises
    ------
    KeyError
        If qfrmt is not one of the expected values above
    """
    qfrmt = fb_get('qfrmt')
    if qfrmt not in ['qint', 'qfrac', 'float32', 'float64']:
        raise KeyError("Invalid value for 'qfrmt', assuming floating-point!")

    return qfrmt in ['qint', 'qfrac']

# -------------------------
def set_fx(fx: bool) -> None:
    """
    Set fixpoint mode by restoring previous fixpoint format
    when `fx == True`, otherwise restore previous float format.
    """
    if fx:
        fb_set('qfrmt', fb_get('qfrmt_fx_last'))
    else:
        fb_set('qfrmt', fb_get('qfrmt_float_last'))

# -------------------------
def fb_get(*keys_tuple: tuple, verbose: bool = True) -> str | int | float | Iterable | dict | None:
    """
    Get the value of a key in the global dict `_fil[0]`. Multiple arguments
    traverse nested dicts:
    fb_get('qfrmt') == fb._fil[0]['qfrmt']
    fb_get('ba', 0) == fb._fil[0]['ba'][0]

    Parameters
    ----------
    keys_tuple : tuple
        Tuple of keys for traversing the nested dictionary.
    verbose : bool
        Whether to log errors and warnings, default is True. Setting this to False
        can be used to detect silently whether a key exists in the dictionary

    Returns
    -------
    str | int | float | Iterable | dict | None
        The value of the specified key in the dictionary, or None if the key
        does not exist or a deep copy if keys_tuple is empty.
    """
    fil_dict = _fil[0]
    if not isinstance(keys_tuple, tuple):
        logger.error("A tuple of keys is needed for traversing the filter dict '%s', not a '%s'!",
                     keys_tuple, type(keys_tuple).__name__)
    if len(keys_tuple) == 0:
        # called without arguments, return a deepcopy of the whole dict
        return copy.deepcopy(fil_dict)

    # traverse nested dict 'fil_dict' using tuple of keys and access subdictionary
    ret = fil_dict
    try:
        for key in keys_tuple:
            ret = ret[key]
            # ret = fil_dict[keys_tuple[0]][keys_tuple[1]][keys_tuple[2]] ...
    except (KeyError, IndexError, TypeError):
        # create a meaningful error message with a string of the failed dict
        if verbose:
            logger.error("Key '%s' does not exist!", _print_dict(keys_tuple))
        return None

    if ret is None and verbose:
        logger.warning("Key '%s' not found in filter dict!", keys_tuple[-1])
    return ret

# -------------------------
def fb_set(*keys_tuple: tuple, backup: bool = False, new_key: bool = False,
           accept_dict: bool = False) -> int:
    """
    Use the individual arguments that have been collected as `keys_tuple` to access a
    nested dict `fil_dict` (default: `_fil[0]`) and write the last item in `keys_tuple` to the dict.

    Example:
    fb_set('fxq', 'q_c_a', 'wf', 12) is equivalent to `_fil[0]['fxq']['q_c_a']['wf'] = 12`
    fb_set('fxq', 'q_c_a', {'wf': 15, 'wi': 0}) is equivalent to
            `_fil[0]['fxq']['q_c_a']['wf'] = 15` and `_fil[0]['fxq']['q_c_a']['wi'] = 0`

    Parameters
    ----------
    keys_tuple : tuple
        Collect arguments into a tuple of keys for traversing the (nested) dictionary, the
        last element is the value to be set. Hence, this element is not used for traversing
        the dictionary.
    backup : bool
        Whether the previous state of the filter dict should be backed up (default: False)
    new_key : bool
        Whether a new key:value pair should be added to the dictionary (default: False).
        If False, an error is generated if the key does not exist, if True, a new key:value pair
        is added to the dictionary. If the key already exists, a warning is issued and the old
        value is overwritten (default: False).
    accept_dict : bool
        Allow a dictionary to be stored as a value in the filter dict, this speeds up storing
        complex data but is dangerous because the keys of the new dict might be different from
        the old dict (default: False).

    Returns
    -------
    int
        The error code; 0 for successful operation, -1 for an error

    Raises
    ------
    KeyError
        If a key does not exist in the dictionary or the tuple of keys is empty

    TypeError
        If `keys_tuple` is not of type Tuple or if it has less than two items
    """
    fil_dict = _fil[0]

    logger.debug("tuple_keys: %s", keys_tuple)

    if backup:
        backup_fil()  # backup old settings

    # Ensure that the tuple consisting of the passed keys is valid
    if not isinstance(keys_tuple, tuple):
        logger.error("A tuple of keys is needed for traversing the filter dict '%s', not a '%s'!",
                     keys_tuple, type(keys_tuple).__name__)
        raise TypeError

    if len(keys_tuple) < 2:
        if isinstance(keys_tuple[0], dict):  # top-level dict
            return _set_dict_subvalues(keys_tuple)

        logger.error("Only one parameter '%s'; key *and* value need to be given", keys_tuple)
        raise KeyError

    set_val = keys_tuple[-1]  # last element is the value to be set
    set_key = keys_tuple[-2]  # second last element is the key for setting

    try:
        # traverse nested dict 'fil_dict' using `keys_tuple` (without `set_val`)
        # and access subdictionary:
        d = _traverse_dict(keys_tuple[:-1], fil_dict)

        # Create a new key:value pair when flag `new_key` is True
        # --------------------------------------------------------
        if new_key:
            return _set_new_key(d, set_key, set_val)

        # Unknown key
        # -----------
        if set_key not in d:
            logger.error("Key '%s' not found in filter dictionary!", set_key )
            raise KeyError

        # Different types of old and new value, check if they are compatible
        # -------------------------------------------------------------------
        if type(set_val) is not type(d[set_key]):
            _ensure_type_compatible(d, set_key, set_val, keys_tuple)

        # Value to be set is a dict. When `accept_dict == True`, assign this dict
        # directly to `set_key` which is fast, but risky.
        # --------------------------------------------------------------
        if isinstance(set_val, dict) and not accept_dict:
            return _set_dict_subvalues(keys_tuple)

        # Set the global quantization format 'qfrmt'.
        # -------------------------------------------------------------------
        if set_key =='qfrmt':
            # Setting the global quantization format 'qfrmt' can change fixpoint mode, so
            # store the last used fixpoint or float format.
            _handle_qfrmt_change(keys_tuple)

            # ======== everything ok, finally update dictionary ========
        d[set_key] = set_val  # update key with new value
        logger.debug("Setting '%s' with value '%s'", _print_dict(keys_tuple[:-1]), set_val)
        # ==========================================================

    except TypeError:
        if backup:
            # Error, undo backup.
            restore_fil()
        return -1

    except KeyError:
        if backup:
            # Error, undo backup.
            restore_fil()
        return -1

    return 0


# =================
# Helper functions
# =================
def _set_new_key(d: dict, set_key: str, set_val: any) -> int:
    """ Create a new key:value pair when flag `new_key` is True """
    if set_key in d:
        logger.warning("Overwriting value '%s' for existing key '%s' in dictionary \n"
                        "\twith new value '%s'!", d[set_key], set_key, set_val)
    d[set_key] = set_val  # set new key:value pair
    return 0

# --------------
def _ensure_type_compatible(d: dict, set_key: str, set_val, keys_tuple: tuple[str]) -> None:
    """ check if two types are similar enough """
    # union of types of current and new value, e.g. {'float', 'float64'}
    types = {type(set_val).__name__, type(d[set_key]).__name__}
    # the following types are considered fully compatible
    if types.issubset({'float', 'float64'}):
        pass
    # the following types are considered mostlycompatible, just issue a warning
    elif types.issubset({'list', 'tuple', 'ndarray'}):
        logger.warning("Possible type mismatch: Setting\n\t'%s' of type '%s' with value "
                        "of similar type '%s'",
                        _print_dict(keys_tuple[:-1]), type(d[set_key]).__name__,
                        type(set_val).__name__)
    else:
        logger.error("Type mismatch: Refusing to set\n\t'%s' of type '%s' "
            "with value of type '%s'",
            _print_dict(keys_tuple[:-1]), type(d[set_key]).__name__,
            type(set_val).__name__)
        raise KeyError

# --------------
def _set_dict_subvalues(keys_tuple: tuple):
    """
    `keys_tuple[-1]` (the value to be set) is a dict, iterate over its keys
    to set the key-value pairs.
    """
    # Get dict to be set from tuple, it's either the last or the only item
    d = keys_tuple[-1]

    for k, v in d.items():
        # Call `fb_set()` recursively to set k:v of the sub-dict `set_val`
        # Remove the sub-dict `set_val == keys_tuple[-1]` from `keys_tuple`
        fb_set(*keys_tuple[:-1], k, v, backup=False, new_key=False,
            accept_dict=False)
    return 0
# --------------
def _handle_qfrmt_change(keys_tuple: tuple) -> None:
    """
    Setting the global quantization format 'qfrmt' can change fixpoint mode, so
    store the last used fixpoint or float format.
    """
    if len(keys_tuple) > 2:
        logger.error("More than one value '%s' for setting 'qfrmt'!", keys_tuple[1:])
        raise KeyError

    if get_fx():  # fixpoint mode, store current fixpoint format
        _fil[0]['qfrmt_fx_last'] = _fil[0]['qfrmt']
    else:  # float mode, store current float format
        _fil[0]['qfrmt_float_last'] = _fil[0]['qfrmt']

# ---------------------------------------------------------
def get_sanitized_fil_keys(all_filters: bool = True, fil_list: list[dict] = None) -> list[dict]:
    """
    Test if the keys of the dicts in `fil_list` are identical to the reference dict `fil_ref`.
    If not, remove the unsupported keys, add missing key:val pairs from the reference dict and
    issue warnings. If `fil_list` is None, use the global filter dict `_fil`.

    Parameters
    ----------
    all_filters: bool
        When True (default), sanitize and return the complete list of 10 filters.
        When False, only sanitize and return the first filter.

    fil_list: list[dict]
        dict to be sanitized (default: None)

    Returns
    -------
    list[dict]:
        The cleaned filter list of dict(s) with only the keys from the reference dict `fil_ref`.
    """
    keys_unsupported = []  # list for unsupported keys
    keys_missing = []  # list for missing keys
    keys_wrong_type = []  # nested dict values with an incompatible type

    def _sanitize_dict(data: dict, reference: dict, path: tuple = ()) -> dict:
        """Recursively keep keys from the reference dict and fill missing defaults."""
        cleaned = {}
        for key, default in reference.items():
            key_path = ".".join((*path, str(key)))
            if key not in data:
                keys_missing.append(key_path)
                cleaned[key] = copy.deepcopy(default)
            elif isinstance(default, dict):
                if isinstance(data[key], dict):
                    cleaned[key] = _sanitize_dict(data[key], default, (*path, str(key)))
                else:
                    keys_wrong_type.append(key_path)
                    cleaned[key] = copy.deepcopy(default)
            else:
                cleaned[key] = data[key]

        keys_unsupported.extend(
            ".".join((*path, str(key))) for key in data if key not in reference
        )
        return cleaned

    if not fil_list:
        if all_filters:
            fil_list = _fil  # list of all filters
        else:
            fil_list = _fil[:1]  # list with only the first filter

    fil_clean = [_sanitize_dict(fil_dict, fil_ref) for fil_dict in fil_list]

    # convert lists of warnings to sets to remove multiple warnings from multiple filter dicts
    if keys_unsupported:
        logger.warning(
            "\n\tThe following keys are ignored as they are not in the filter reference dict:"
            "\n\t%s", sorted(set(keys_unsupported)))
    if keys_missing:
        logger.warning(
            "\n\tThe following keys are missing, they are copied from the reference dict:\n"
            "\t%s", sorted(set(keys_missing)))
    if keys_wrong_type:
        logger.warning(
            "\n\tThe following nested dictionary values have an incompatible type, "
            "they are replaced with values from the reference dict:\n\t%s",
            sorted(set(keys_wrong_type)))

    return fil_clean

# ---------------------------------------------------------
def sanitize_fil_values(fil_list: list[dict]) -> list[dict] | None:
    """
    Sanitize *values* for data keys ('sos', 'zpk', 'ba') in filter dictionary / dictionaries,
    they all should be NDArrays. If not, try to correct the data type or try to convert
    them from one of the other data entries. If this does not work, return error code 1.

    Parameters
    ----------
    fil_list : list[dict]
        The filter(s) that will be stored in `_fil`.

    Returns
    -------
    list[dict] | None:
        list of 1 or 10 filter dicts
        None if value had the wrong type or key did not exist
    """
    def _sanitize_ndarray(fil_dict: dict, k: str) -> int:
        """
       Helper function to sanitize the value for keys with NDArray values
        """
        # Check for existence of key k
        if k not in fil_dict:
            logger.error("Missing key '%s', cancelling file operation.", k)
            return 1

        # check whether fil_dict[k] is an iterable
        if not isinstance(fil_dict[k], (np.ndarray, list, tuple)):
            logger.error(
                "Unsuitable data type '%s' for '%s', cancelling file operation.",
                type(fil_dict[k]).__name__, k)
            return 1

        # fil_dict[k] is not a numpy array but can be converted:
        if isinstance(fil_dict[k], (list, tuple)):
            # convert list / tuple to numpy array
            fil_dict[k] = iter2ndarray(fil_dict[k])

        # fil_dicts need to be two-dimensional arrays
        if np.ndim(fil_dict[k]) != 2:
            logger.error("Key '%s' has only %d-dimensional data, cancelling file operation.",
                         k, np.ndim(fil_dict[k]))
            return 1

        return 0

    # ---------------------------------------------------------------
    def _sanitize_fil_values_i(fil_dict: dict) -> dict:
        """
        Helper function to sanitize values in a single filter dict
        """
        for k in fil_dict:
            # Bytes need to be decoded for py3 to be used as keys later on
            if isinstance(fil_dict[k], bytes):
                fil_dict[k] = fil_dict[k].decode('utf-8')
            if fil_dict[k] is None:
                logger.warning("_fil[%s] has no value!", k)

        # Check existence of key and value data type for the following three keys:
        for k in ('ba', 'zpk', 'sos'):
            if _sanitize_ndarray(fil_dict, k):
                # error messages have been printed in _sanitize_ndarray()
                return None

        # check whether fil_dict['ba'] has 1 or two rows b or b, a
        if np.shape(fil_dict['ba'])[0] > 2:
            logger.error(
                "Unsuitable shape %s of 'ba' data, cancelling file operation.",
                np.shape(fil_dict['ba']))
            return None

        # check whether fil_dict['zpk'] has three rows z, p, k
        if np.shape(fil_dict['zpk'])[0] != 3:
            logger.error(
                "Unsuitable shape %s of 'zpk' data, cancelling file operation.",
                np.shape(fil_dict['zpk']))
            return None

        # check whether fil_dict['sos'] has 6 rows
        if np.shape(fil_dict['sos'])[1] != 6:
            logger.warning("Unsuitable shape %s of 'sos' data, creating empty entry.",
                np.shape(fil_dict['sos']))
            return None

        if not isinstance(fil_dict['sos'], (np.ndarray, list, tuple)):
            logger.error("Unsuitable 'sos' data type '%s', creating empty entry.",
                            type(fil_dict['sos']).__name__)
            return None

        return fil_dict
    # ------------------------------------
    for i, d in enumerate(fil_list):
        d_san = _sanitize_fil_values_i(d)
        if not d_san:  # an error ocurred
            return None
        fil_list[i] = d_san
    return fil_list

# -------------------------------------------------------
def dict2fil(fil_list: list[dict]) -> None:
    """ Copy the dict(s) in the passed list to the global filter dict `_fil` """
    for i, d in enumerate(fil_list):
        _fil[i] = d

def fil2dict() -> list[dict]:
    """ Return the global filter dict `_fil` """
    return _fil

# ------------------------------------------------------------------------------
class _BackupFilterDict(QObject):
    """
    Class to provide mechanism for backing up and restoring the global filter dict `_fil[0]`.

    sig_tx({'filt_changed'}) is emitted when the global dict is restored.
    """
    # class variables (shared between instances if more than one exists)
    sig_tx = pyqtSignal(object)  # outgoing

    def __init__(self):
        super().__init__()
        # undo step, limited to 0 ... UNDO_LEN. This prevents exceeding the available
        # UNDO_LEN memories and trying to restore more than the stored copies
        self.undo_stp = 0
        self.undo_ptr = 0  # pointer to current undo memory % UNDO_LEN

    # -------------------------------------------------------------------------
    def emit(self, dict_sig) -> None:
        """
        Access imported function `emit()` as instance method, passing `self`
        with its attributes
        """
        emit(self, dict_sig)

    # -------------------------
    def restore_fil(self) -> int:
        """
        Restore current global dict `_fil[0]` from undo memory `_fil_undo`

        Returns
        -------
        int
            -1: undo buffer empty, nothing restored
            0: successful restore
        """

        # undo buffer is empty, don't restore anything
        if self.undo_stp < 1:
            self.undo_stp = 0
            return -1

        _fil[0] = copy.deepcopy(_fil_undo[self.undo_ptr])
        logger.warning("%s_%s filter restored from undo memory", fb_get('rt'), fb_get('fo'))
        self.undo_stp -= 1
        self.undo_ptr = (self.undo_ptr + UNDO_LEN - 1) % UNDO_LEN
        logger.warning("Restore undo: Undo ptr = %s, id = %s / %s",
                       self.undo_ptr, id(_fil_undo[1]), id(_fil_undo[2]))
        self.emit({'data_changed': 'filter_loaded'})
        return 0

    # -------------------------
    def backup_fil(self) -> int:
        """
        Store current global dict `_fil[0]` to undo memory `_fil_undo`

        Returns
        -------
        int
            undo step, limited to 0 ... UNDO_LEN
        """

        # prevent buffer overflow
        self.undo_stp += 1
        self.undo_stp = min(self.undo_stp, UNDO_LEN)
        # increase buffer pointer, allowing for circular wrap around
        self.undo_ptr = (self.undo_ptr + 1) % UNDO_LEN
        _fil_undo[self.undo_ptr] = copy.deepcopy(_fil[0])
        logger.warning("Backup: Undo ptr = %s, id = %s / %s",
                       self.undo_ptr, id(_fil_undo[1]), id(_fil_undo[2]))
        logger.warning("%s_%s filter backed up to undo memory", fb_get('rt'), fb_get('fo'))
        return self.undo_stp

# -------------------------------------------------
# import this from other modules
backup_filter_dict = _BackupFilterDict()
backup_fil = backup_filter_dict.backup_fil
restore_fil = backup_filter_dict.restore_fil

# ===============================================================================================

if __name__ == '__main__':
    # Run widget standalone with `python -m pyfda.filterbroker`
    logging.basicConfig()  # setup a basic logger

    print('zpk: ' + str(fb_get('zpk', 0)))
    print('fxq q_acc WF: ' + str(fb_get('fxq', 'q_acc', 'wf')))
    print('fxq QI WF: ' + str(fb_get('fxq', 'q_i', 'wf')))
    fb_set('ft', 'CIC')
    print('ft: ' + str(fb_get('ft')))
    print("Expected error: Wrong type, should be str:")
    fb_set('ft', 23)  # wrong type, should be str
    print("Expected error: Key does not exist")
    fb_set('xxx', 13)  # key does not exist
    fb_set('xxx', 13, new_key=True)  # create new key
    print('xxx: ' + str(fb_get('xxx')))  # ... and read it back
    fb_set('fxq', 'q_acc', 'wf', 12)  # set a key within a sub-dict
    print('fxq q_acc WF: ' + str(fb_get('fxq', 'q_acc', 'wf')))  # ... and read it back
    print('fxq q_acc 1: ' + str(fb_get('fxq', 'q_acc')))  # ... and read the whole sub-dict
    fb_set('fxq', 'q_acc', {'wf': 1, 'wi': 2})  # set a sub-dict
    print('fxq q_acc 2: ' + str(fb_get('fxq', 'q_acc')))  # ... and read it back
    print("Expected error: Setting a sub-dict with wrong key 'WA'")
    fb_set('fxq', 'q_acc', {'wf': 1, 'WA': 2, 'quant': 'well...'})  # set a sub-dict with wrong key
    print('fxq q_acc 3: ' + str(fb_get('fxq', 'q_acc')))  # ... and read it back

    fb_set('fxq', {'q_acc': {'wf': 49, 'wi': 50}})  # set a nested sub-dict
    print('fxq q_acc 4: ' + str(fb_get('fxq', 'q_acc')))  # ... and read it back
    print("Expected error: Wrong type for WF (in subdictionary)")
    fb_set('fxq', 'q_acc', {'wf': 'a', 'wi': 5, 'n_over': 7})  # wrong type for WF
    print('fxq q_acc 5: ' + str(fb_get('fxq', 'q_acc')))  # ... and read it back
