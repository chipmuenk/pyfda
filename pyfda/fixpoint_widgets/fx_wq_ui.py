# -*- coding: utf-8 -*-
#
# This file is part of the pyfda project hosted at https://github.com/chipmuenk/pyfda
#
# Copyright © pyfda Project Contributors
# Licensed under the terms of the MIT License
# (see file LICENSE in root directory for details)

"""
Subwidget for selecting and displaying fixpoint quantization / overflow options.
"""
import logging
import sys

from pyfda.filterbroker import get_fx, fb_get
import pyfda.libs.pyfda_fix_lib as fx
from pyfda.libs.compat import (
    Qt, QWidget, QLabel, QLineEdit, QComboBox, QIcon,
    QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, pyqtSignal)
from pyfda.libs.pyfda_num_lib import safe_eval
from pyfda.libs.pyfda_text_lib import to_html
from pyfda.libs.pyfda_qt_lib import (
    qcmb_box_populate, qget_cmb_box, qset_cmb_box, qstyle_widget, emit)
from pyfda.libs.pyfda_qt_classes import PushButton
from pyfda.pyfda_rc import params

logger = logging.getLogger(__name__)

CMB_Q_ITEMS = [
    "Select the kind of quantization.",
    ("round", "Round",
    "<span>Round towards nearest representable number</span>"),
    ("fix", "Fix", "Round towards zero"),
    ("floor", "Floor", "<span>Round towards negative infinity / "
    "two's complement truncation.</span>"),
    ("none", "None",
    "<span>No quantization (only for debugging)</span>")
    ]
CMB_OV_ITEMS = [
    "<span>Select overflow behaviour.</span>",
    ("wrap", "Wrap", "Two's complement wrap around"),
    ("sat", "Sat",
    "<span>Saturation, i.e. limit at min. / max. value</span>"),
    ("none", "None",
    "<span>No overflow behaviour (only for debugging)</span>")
    ]
CMB_W_ITEMS = [
    "<span>Select word format manually / automatically</span>",
    ("m", "M", "<span><b>Manual</b> entry of integer and fractional "
    "word length.</span>"),
    ("a", "A", "<span><b>Automatic</b> estimation of required integer "
        "and fractional word length.</span>")
    ]

# ------------------------------------------------------------------------------
class FxWqUI(QWidget):
    """
    Subwidget for selecting and displaying fixpoint quantization / overflow options.

    When ui subwidgets are modified, the dictionary specified during the construction
    is modified.

    Subwidgets can be modified by calling the instance method `dict2ui(q_dict)`.
    q_dict is an optional quantization dict, when omitted, the dictionary passed
    during construction is used.

    Constructor parameters
    ----------------------
    q_dict: dict
        A dictionary containing the quantization settings that can be modified via
        the UI of this widget. This is usually a global quantization dict like
        `<filter dict>['fxq']['q_c_b']`, it can also be a local dict.

        Attention: The dict is passed by reference, its values are modified via the UI.
        The quantizer dict `self.Q.q_dict` contains a copy of these keys / values.

    objectName: str
        The string  is used to set the objectName of the Qt widget.

    Returns
    -------
    None

    The values for the following keys can be modified via the UI:

    - `quant`   : quantization behaviour
    - `ovfl`    : overflow behaviour
    - `WI`      : number of integer bits
    - `WF`      : number of fractional bits

    Programmatically, the values for the following keys can be modified.
    - `w_a_m`   : automatic or manual update of word format


    Widget (UI) settings are stored in the local `ui_dict` dictionary with the keys and
    their default settings described below.


        Key         : Default value             # Comment
    ----------------:---------------------------#-------------------------------------
    'label'         : ''                        # widget text label, usually set by the
    'label_q'       : 'Quant.'                  # subwidget text label
    'CMB_Q_ITEMS'   : List with tooltip and combo box choices (default: 'round', 'fix',
                    'floor'), see `pyfda_qt_lib.qcmb_box_populate()` or code below

    'label_ov'      : 'Ovfl.'                   # subwidget text label
    'CMB_OV_ITEMS'  : List with tooltip and combo box choices (default: 'wrap', 'sat')

    'fractional'    : True                      # Display WF, otherwise WF=0
    'lbl_sep'       : '.'                       # label between WI and WF field
    'max_led_width' : 30                        # max. length of lineedit field
    'wi_len'        : 2                         # max. number of integer *digits*
    'wi_tip'        : 'Number of integer bits'  # Mouse-over tooltip
    'wf_len'        : 2                         # max. number of frac. *digits*
    'wf_tip'        : 'Number of frac. bits'    # Mouse-over tooltip

    'lock_vis'      : 'off''                    # Pushbutton for locking visible
    'tip_lock'      : 'Sync input/output quant.'# Tooltip for lock push button

    'cmb_w_vis'     : 'off'                     # Is Auto/Man. selection visible?
                                                #  ['a', 'm', 'f']
    'CMB_W_ITEMS'   : List with tooltip and combo box choices
    'count_ovfl_vis': 'on'                      # Is overflow counter visible?
                                                #   ['on', 'off', 'auto']
    'msb_lsb_vis'   : 'off'                     # Are MSB / LSB settings visible?

    All labels support HTML formatting.

    When instantiating the widget, these settings can be modified with keyword
    parameters, e.g.:

    ```
        self.wdg_wq_accu = FxWqUI(
            fb_get('fxq', 'q_acc'), objectName='wdg_wq_accu_inst',
            label='<b>Accu Quantizer <i>Q<sub>A&nbsp;</sub></i>:</b>')
    ```
    """
    # sig_rx = pyqtSignal(object)  # incoming
    sig_tx = pyqtSignal(object)  # outcgoing

    def __init__(self, q_dict: dict, objectName: str = 'fx_ui_wq_inst',
                 **kwargs) -> None:
        super().__init__()

        self.setObjectName(objectName)
        if not q_dict:
            raise ValueError("FxWqUI: No quantization dictionary passed!")

        # TODO: Is passing q_dict by reference a bug or not?

        # default settings for q_dict
        # q_dict_default = {'wi': 0, 'wf': 15, 'w_a_m': 'm', 'quant': 'round',
        #                   'ovfl': 'sat'}
        # make a deep copy of passed dictionary to prevent messing it up
        # self.q_dict = copy.deepcopy(q_dict)
        # merge 'q_dict_default' into `self.q_dict``, prioritizing `self.q_dict`` entries
        # merge_dicts_hierarchically(self.q_dict, q_dict_default)

        self.q_dict = q_dict

        self._construct_ui(**kwargs)

    # This is not needed, it is called from one level above
    # # --------------------------------------------------------------------------
    # def process_sig_rx(self, dict_sig=None):
    #     """ Update the UI when the quantization dictionary has been updated outside
    #         (signal `{'fx_sim': 'specs_changed'}` received)"""

    #     logger.warning("sig_rx:\n%s", dict_sig)

    #     if 'fx_sim' in dict_sig and dict_sig['fx_sim'] == 'specs_changed':
    #         self.dict2ui()

    # -------------------------------------------------------------------------
    def emit(self, dict_sig: dict) -> None:
        """
        Access imported function `emit()` as instance method, passing `self`
        with its attributes
        """
        emit(self, dict_sig)

    # --------------------------------------------------------------------------
    def _construct_ui(self, **kwargs) -> None:
        """ Construct widget """
        # default widget settings:
        ui_dict = {'label': '',
                   'label_q': 'Quant.', 'cmb_q_items': CMB_Q_ITEMS,
                   'label_ov': 'Ovfl.', 'cmb_ov_items': CMB_OV_ITEMS,
                   #
                   'lbl_sep': '.', 'max_led_width': 30,
                   'wi_len': 2, 'wi_tip': 'Number of integer bits',
                   'wf_len': 2, 'wf_tip': 'Number of fractional bits',
                   'fractional': True,
                   'cmb_w_vis': 'on', 'cmb_w_items': CMB_W_ITEMS,
                   'lock_vis': 'off',
                   'tip_lock':
                       '<span>Sync input and output quantization formats.</span>',
                   'count_ovfl_vis': 'auto', 'msb_lsb_vis': 'off'
                   }

        # update local `ui_dict` with keyword arguments passed during construction
        for key, val in kwargs.items():
            if key not in ui_dict:
                logger.warning("Unknown key '%s'", key)
            else:
                ui_dict.update({key: val})

        lbl_wdg = QLabel(ui_dict['label'], self)

        self.cmb_quant = QComboBox(self, objectName='quant')
        idx = qcmb_box_populate(self.cmb_quant, ui_dict['cmb_q_items'], self.q_dict['quant'])
        if idx == -1:
            logger.warning(
                'Initialization value "%s" was not found in "quant" combo box.',
                self.q_dict['quant']
            )

        self.cmb_ovfl = QComboBox(self, objectName='ovfl')
        idx = qcmb_box_populate(self.cmb_ovfl, ui_dict['cmb_ov_items'], self.q_dict['ovfl'])
        if idx == -1:
            logger.warning(
                'Initialization value "%s" was not found in "ovfl" combo box.',
                self.q_dict['ovfl']
            )

        # ComboBox size is adjusted automatically to fit the longest element
        self.cmb_quant.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.cmb_ovfl.setSizeAdjustPolicy(QComboBox.AdjustToContents)

        self.cmb_w = QComboBox(self, objectName="cmb_w")
        idx = qcmb_box_populate(self.cmb_w, ui_dict['cmb_w_items'], self.q_dict['w_a_m'])
        if idx == -1:
            logger.warning(
                'Initialization value "%s" was not found in "auto/man" combo box.',
                self.q_dict['w_a_m']
            )
        self.cmb_w.setVisible(ui_dict['cmb_w_vis'] == 'on')

        self.but_lock = PushButton(self, icon=QIcon(':/lock-locked.svg'))
        self.but_lock.setVisible(ui_dict['lock_vis'] == 'on')
        self.but_lock.setToolTip(ui_dict['tip_lock'])
        self.but_lock.setFixedWidth(self.but_lock.height())
        # retain size of lock widget even when hidden
        sp_retain = self.but_lock.sizePolicy()
        sp_retain.setRetainSizeWhenHidden(True)
        self.but_lock.setSizePolicy(sp_retain)

        self.led_wi = QLineEdit(self, objectName='wi')
        self.led_wi.setToolTip(ui_dict['wi_tip'])
        self.led_wi.setMaxLength(ui_dict['wi_len'])  # maximum of 2 digits
        self.led_wi.setFixedWidth(ui_dict['max_led_width'])  # width of lineedit in points

        self.lbl_sep1 = QLabel(to_html(ui_dict['lbl_sep'], frmt='b'), self)
        self.lbl_sep1.setVisible(ui_dict['fractional'])
        self.lbl_sep2 = QLabel(to_html(')', frmt='b'), self)
        self.lbl_sep2.setVisible(False)

        self.led_wf = QLineEdit(self, objectName='wf')
        self.led_wf.setToolTip(ui_dict['wf_tip'])
        self.led_wf.setMaxLength(ui_dict['wf_len'])  # maximum of 2 digits
        self.led_wf.setFixedWidth(ui_dict['max_led_width'])  # width of lineedit in points
        self.led_wf.setVisible(ui_dict['fractional'])

        self.count_ovfl_vis = ui_dict['count_ovfl_vis']
        self.lbl_ovfl_count = QLabel(to_html("N_ov = 0"))
        self.lbl_ovfl_count.setAutoFillBackground(True)

        self.msb_lsb_vis = ui_dict['msb_lsb_vis']

        # -------------------------------------------------------------------
        # MSB / LSB values
        # ---------------------------------------------------------------------
        self.lbl_msb = QLabel(self)
        self.lbl_msb.setText("undefined")

        self.lbl_lsb = QLabel(self)
        self.lbl_lsb.setText("undefined")

        lay_h_w = QHBoxLayout()
        lay_h_w.addWidget(self.led_wi)
        lay_h_w.addWidget(self.lbl_sep1)
        lay_h_w.addWidget(self.led_wf)
        lay_h_w.addWidget(self.lbl_sep2)
        lay_h_w.setContentsMargins(0, 0, 0, 0)

        lay_g = QGridLayout()
        lay_g.setColumnStretch(1, 10)
        # first row
        lay_g.addWidget(lbl_wdg, 0, 0)
        lay_g.addWidget(self.but_lock, 0, 3)
        lay_g.addWidget(self.cmb_w, 0, 4)
        lay_g.addLayout(lay_h_w, 0, 5)
        # second row
        lay_g.addWidget(self.lbl_ovfl_count, 1, 0)
        lay_g.addWidget(self.cmb_ovfl, 1, 3, 1, 2)
        lay_g.addWidget(self.cmb_quant, 1, 5)
        # third row - MSB / LSB
        lay_g.addWidget(self.lbl_msb, 2, 0, 1, 2)
        lay_g.addWidget(self.lbl_lsb, 2, 3, 1, 3, Qt.AlignRight)
        lay_g.setContentsMargins(5, 5, 5, 5)

        frm_main = QFrame(self)
        frm_main.setLayout(lay_g)

        lay_v_main = QVBoxLayout()  # Widget main layout
        lay_v_main.addWidget(frm_main)
        lay_v_main.setContentsMargins(0, 0, 0, 0)

        self.setLayout(lay_v_main)

        # ----------------------------------------------------------------------
        # INITIAL SETTINGS OF UI AND FIXPOINT QUANTIZATION OBJECT
        # ----------------------------------------------------------------------
        WI = int(self.q_dict['wi'])
        WF = int(self.q_dict['wf'])
        # W = WI + WF + 1
        self.led_wi.setText(str(WI))
        self.led_wf.setText(str(WF))

        # create fixpoint quantization object from passed quantization dict
        self.Q = fx.Fixed(self.q_dict)
        # use only self.Q.q_dict from here on!!

        # initialize button icon
        self.but_lock_update_icon(self.but_lock.isChecked())

        # ----------------------------------------------------------------------
        # GLOBAL SIGNALS
        # ----------------------------------------------------------------------
        # self.sig_rx.connect(self.process_sig_rx)
        # ----------------------------------------------------------------------
        # LOCAL SIGNALS & SLOTs
        # ----------------------------------------------------------------------
        self.cmb_ovfl.currentIndexChanged.connect(self.ui2dict)
        self.cmb_quant.currentIndexChanged.connect(self.ui2dict)
        self.led_wi.editingFinished.connect(self.ui2dict)
        self.led_wf.editingFinished.connect(self.ui2dict)
        self.cmb_w.currentIndexChanged.connect(self.ui2dict)

        self.but_lock.clicked.connect(self.but_lock_checked)

        # initialize the UI from the global dictionary
        self.dict2ui()
        # reset overflow counter and update MSB / LSB display
        self.update_ovfl_cnt()

    # --------------------------------------------------------------------------
    def but_lock_checked(self) -> None:
        """
        Update the icon of the push button depending on its state (checked or not)
        and fire the signal {'ui_local_changed': 'but_lock'}
        """
        self.but_lock_update_icon(self.but_lock.isChecked())
        self.emit({'sender_name': self.objectName(), 'ui_local_changed': 'but_lock'})

    # --------------------------------------------------------------------------
    def but_lock_update_icon(self, checked: bool) -> None:
        """
        Update the icon of the push button depending on its state
        """
        if checked:
            self.but_lock.setIcon(QIcon(':/lock-locked.svg'))
        else:
            self.but_lock.setIcon(QIcon(':/lock-unlocked.svg'))

    # --------------------------------------------------------------------------
    def update_ovfl_cnt(self) -> None:
        """
        Update the overflow counter and MSB / LSB display (if visible)
        """
        # -------
        # frm = inspect.stack()[1]
        # logger.warning(f"update: {id(self)}|{id(self.q_dict)}:"
        #              f"{self.q_dict['n_over']} "
        #              f"{inspect.getmodule(frm[0]).__name__.split('.')[-1]}."
        #              f"{frm[3]}:{frm[2]}")

        if self.count_ovfl_vis == 'off':
            self.lbl_ovfl_count.setVisible(True)
            self.lbl_ovfl_count.setEnabled(False)
            self.lbl_ovfl_count.setText(to_html("<b>&nbsp;&nbsp; -----</b>"))
        elif self.count_ovfl_vis == 'auto' and self.Q.q_dict['n_over'] == 0:
            self.lbl_ovfl_count.setVisible(False)
        elif self.count_ovfl_vis == 'on' or\
                self.count_ovfl_vis == 'auto' and self.Q.q_dict['n_over'] > 0:

            self.lbl_ovfl_count.setVisible(True)
            self.lbl_ovfl_count.setText(
                to_html(
                    f"<b><i>&nbsp;&nbsp;N_ov </i>= {self.Q.q_dict['n_over']}</b>"))
            if self.Q.q_dict['n_over'] == 0:
                qstyle_widget(self.lbl_ovfl_count, "normal")
            else:
                qstyle_widget(self.lbl_ovfl_count, "error")
        else:
            logger.error("Unknown option count_ovfl_vis = '%s'", self.count_ovfl_vis)

    # --------------------------------------------------------------------------
    def ui2dict(self) -> None:
        """
        This method is triggered when one of the subwidgets for `ovfl`, `quant`, `WI`, `WF`,
        `w_a_m` trigger is modified.

        Update local quantization dict `self.Q.q_dict` and global quantization dict `self.q_dict`
        with the new values from the UI.

        Emit a signal with `{'ui_local_changed': <objectName of the sender>}`.
        """
        # read, sanitize and write back to UI fractional part WF
        WF = int(safe_eval(self.led_wf.text(), self.Q.q_dict['wf'], return_type="int",
                           sign='poszero'))
        self.led_wf.setText(str(WF))

        # read, sanitize and write back to UI integer part WI of word length. In 'qfrac' mode,
        # the WI field shows the number of integer bits, in 'qint' mode, it shows the total word
        # length W. In both cases, the value for 'wi' is stored in the dicts.
        WI = int(safe_eval(self.led_wi.text(), self.Q.q_dict['wi'] + WF + 1, return_type="int",
                           sign='poszero'))
        if fb_get('qfrmt') == 'qint' and WI <= WF:
            logger.warning(
                "Total word length has to be larger than Fractional scaling WF = %s!", WF)
            WI = self.Q.q_dict['wi'] + WF + 1
        self.led_wi.setText(str(WI))

        if fb_get('qfrmt') == 'qint':
            WI = WI - WF - 1

        ovfl = qget_cmb_box(self.cmb_ovfl)
        quant = qget_cmb_box(self.cmb_quant)
        w_a_m = qget_cmb_box(self.cmb_w)
        if w_a_m not in {'m', 'a', 'f'}:
            logger.error("Unknown option '%s' for cmb_w combobox!", w_a_m)

        # update quantizer dict and derived quantities like W and reset counters
        self.Q.update_qdict(
            {'ovfl': ovfl, 'quant': quant, 'wi': WI, 'wf': WF, 'w_a_m': w_a_m})
        # update global filter dict
        self.q_dict.update(self.Q.q_dict)
        # update display of WI and WF depending on fixpoint mode
        self._update_wi_wf()

        if self.sender():
            # logger.error("sender = %s", self.sender().objectName())
#             if self.sender().objectName() == 'cmb_w':
#                self._enable_subwidgets()  # enable / disable WI and WF subwidgets
            dict_sig = {'sender_name': self.objectName(),
                        'ui_local_changed': self.sender().objectName()}
            self.emit(dict_sig)
        else:
            logger.error("Sender has no object name!")

    # --------------------------------------------------------------------------
    def dict2ui(self, q_dict: dict | None = None) -> None:
        """
        Use the passed quantization dict `q_dict` to update:

        * UI subwidgets `WI`, `WF` `quant`, `ovfl`, `cmb_w`
        * the instance quantizer object `self.Q.q_dict`
        * overflow counters need to be updated from calling instance

        If `q_dict is None`, use data from the quantizer dict `self.Q.q_dict`
        instead, this can be used to update the UI.
        """
        if q_dict is None:
            q_dict = self.q_dict  # update UI from instance / global qdict
        else:
            for k in q_dict:
                if k not in {'quant', 'ovfl', 'wi', 'wf', 'w_a_m', 'n_over'}:
                    logger.warning("Unknown quantization dict key '%s'", k)

        # Update all non-numeric instance quantization dict entries from passed `q_dict`
        # Auto-calculation of integer bits etc. needs to performed in parent subwidget!
        if 'w_a_m' in q_dict:
            i = qset_cmb_box(self.cmb_w, q_dict['w_a_m'])
            if i < 0:
                logger.error("Unknown value q_dict['w_a_m'] = %s", q_dict['w_a_m'])

        if 'quant' in q_dict:
            i = qset_cmb_box(self.cmb_quant, q_dict['quant'])
            if i < 0:
                logger.error("Unknown value q_dict['quant'] = %s", q_dict['quant'])

        if 'ovfl' in q_dict:
            i = qset_cmb_box(self.cmb_ovfl, q_dict['ovfl'])
            if i < 0:
                logger.error("Unknown value q_dict['ovfl'] = %s", q_dict['ovfl'])

        WI = safe_eval(
            q_dict['wi'], self.Q.q_dict['wi'], return_type="int", sign='poszero')

        self.led_wi.setText(str(WI))

        WF = safe_eval(
            q_dict['wf'], self.Q.q_dict['wf'], return_type="int", sign='poszero')
        self.led_wf.setText(str(WF))

        self.Q.update_qdict(q_dict)  # update quantization object and derived parameters

        self._update_wi_wf()  # set WI / WF widgets visibility depending on 'w_a_m'

    # --------------------------------------------------------------------------
    def _update_wi_wf(self) -> None:
        """
        Update display, visibility / writability of integer and fractional part of the
        quantization format. depending on `get_fx()` ...['qfrmt'] and
        ...['w_a_m'] settings
        """
        self.led_wi.setVisible(get_fx())
        self.led_wf.setVisible(get_fx())

        if not get_fx():  # float modes
            self.lbl_sep1.setText(to_html("---", frmt='b'))
            self.lbl_sep2.setVisible(False)
        elif fb_get('qfrmt') == 'qint':
            self.lbl_sep1.setText(to_html("(", frmt='b'))
            self.led_wf.setToolTip("Scale factor 2<sup>-WF</sup>")
            self.led_wi.setText(str(self.Q.q_dict['wi'] + self.Q.q_dict['wf'] + 1))
            self.led_wi.setToolTip("Total number of bits")
            self.lbl_sep2.setVisible(True)

            lsb = 1.
            msb = 2. ** (self.Q.q_dict['wi'] + self.Q.q_dict['wf'] - 1)
        elif fb_get('qfrmt') == "qfrac":
            self.lbl_sep1.setText(to_html(".", frmt='b'))
            self.led_wf.setToolTip("Number of fractional bits")
            self.led_wi.setText(str(self.Q.q_dict['wi']))
            self.led_wi.setToolTip("Number of integer bits")
            self.lbl_sep2.setVisible(False)

            lsb = 2 ** -self.Q.q_dict['wf']
            msb = 2. ** (self.Q.q_dict['wi'] - 1)
        else:
            logger.error("Unknown quantization format '%s'", fb_get('qfrmt'))

        self.led_wf.setText(str(self.Q.q_dict['wf']))


        if self.msb_lsb_vis == 'off' or not get_fx():
            # Don't show any data
            self.lbl_msb.setVisible(False)
            self.lbl_lsb.setVisible(False)
        elif self.msb_lsb_vis == 'max':
            # Show max_val and LSB data
            self.lbl_msb.setVisible(True)
            self.lbl_lsb.setVisible(True)
            self.lbl_msb.setText(
                "<b><i>&nbsp;&nbsp;Max</i><sub>10</sub> = </b>"
                f"{2. * msb - lsb:.{params['FMT_ba']}g}")
            self.lbl_lsb.setText(
                f"<b><i>LSB</i><sub>10</sub> = </b>{lsb:.{params['FMT_ba']}g}")
        elif self.msb_lsb_vis == 'msb':
            # Show MSB and LSB data
            self.lbl_msb.setVisible(True)
            self.lbl_lsb.setVisible(True)
            self.lbl_msb.setText(
                "<b><i>&nbsp;&nbsp;MSB</i><sub>10</sub> = </b>"
                f"{msb:.{params['FMT_ba']}g}")
            self.lbl_lsb.setText(
                f"<b><i>LSB</i><sub>10</sub> = </b>{lsb:.{params['FMT_ba']}g}")
        else:
            logger.error("Unknown option msb_lsb_vis = '%s'", self.msb_lsb_vis)

        self._enable_subwidgets()

    # --------------------------------------------------------------------------
    def _enable_subwidgets(self) -> None:
        """
        Enable integer and fractional part of the quantization format, depending on
        'w_a_m' settings.
        """
        self.led_wi.setEnabled(self.Q.q_dict['w_a_m'] == 'm')
        self.led_wf.setEnabled(self.Q.q_dict['w_a_m'] == 'm')
# ==============================================================================
if __name__ == '__main__':
    # Run widget standalone with `python -m pyfda.fixpoint_widgets.fx_ui_wq`

    from pyfda.libs.compat import QApplication
    from pyfda.pyfda_rc import QSS

    app = QApplication(sys.argv)
    app.setStyleSheet(QSS.QSS_RC)

    mainw = FxWqUI({}, label='<b>Quantizer</b>', label_2="for the masses")
    app.setActiveWindow(mainw)
    mainw.show()
    sys.exit(app.exec_())
