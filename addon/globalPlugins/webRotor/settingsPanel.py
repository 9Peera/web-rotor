# -*- coding: utf-8 -*-
# Web Rotor add-on for NVDA
# หน้าตั้งค่าเว็บโรเตอร์ เป็นหมวดหนึ่งในหน้าต่างการตั้งค่าของ NVDA (NVDA > ตั้งค่า > การตั้งค่า > Web Rotor)
# ตามแนวทางมาตรฐานของ NVDA: SettingsPanel จัดการ prePopup/postPopup, ปุ่ม OK/Cancel/Apply
# และการเปิดซ้อนให้เอง ส่วนเสริมไม่ต้องสร้างหน้าต่างเอง

import wx
import gui
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel
import ui

from . import categories as cat
from . import compat
from . import conflicts
from . import strings


class WebRotorSettingsPanel(SettingsPanel):
	"""หมวด Web Rotor ในการตั้งค่าของ NVDA
	- ภาษาที่ใช้แสดงผลของเว็บโรเตอร์ (ไทย/อังกฤษ) แยกจากภาษาของ NVDA
	- ติ๊กเลือกหมวดหมู่ และเลื่อนขึ้น/ลง เพื่อจัดลำดับการหมุน (ลำดับในลิสต์ = ลำดับเมื่อกดลูกศรขวาในโรเตอร์)
	- ตัวเลือกให้ NVDA+F7 เปิดเว็บโรเตอร์ และตัวเลือกบล็อกคำสั่งอื่น (ปิดเป็นค่าเริ่มต้นทั้งคู่)
	- แสดงปุ่มลัดที่ชนกับส่วนเสริมอื่น พร้อมปุ่มแก้ไข (ทำเมื่อผู้ใช้ยืนยันเท่านั้น, กฎข้อ 9)
	"""

	# ตั้งค่าใหม่ทุกครั้งที่โหลดส่วนเสริมหรือเปลี่ยนภาษา (ดู refreshTitle)
	title = "Web Rotor"
	# GlobalPlugin ของเว็บโรเตอร์ ใช้ตรวจปุ่มลัดที่ชนกัน (ตั้งโดย GlobalPlugin.__init__)
	plugin = None

	@classmethod
	def refreshTitle(cls):
		cls.title = strings.tr("settingsPanelTitle")

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		sHelper.addItem(wx.StaticText(self, label=strings.tr("settingsInstructions")))

		# --- ภาษา ---
		self.languageChoice = sHelper.addLabeledControl(
			strings.tr("languageLabel"),
			wx.Choice,
			choices=[strings.tr("languageEnglish"), strings.tr("languageThai")],
		)
		self.languageChoice.SetSelection(1 if strings.getLang() == "th" else 0)

		# --- หมวดหมู่ ---
		enabled = cat.getEnabledCategories()
		# หมวดที่เปิดใช้อยู่ก่อน (ตามลำดับที่ตั้งไว้) แล้วตามด้วยหมวดที่ยังไม่เปิด
		self._itemTypes = list(enabled) + [i for i in cat.MASTER_ORDER if i not in enabled]
		self.checkList = sHelper.addLabeledControl(
			strings.tr("categoriesListLabel"),
			compat.CheckListBox,
			choices=[cat.getLabel(i) for i in self._itemTypes],
		)
		self.checkList.SetMinSize(self.scaleSize((420, 260)))
		for idx, itemType in enumerate(self._itemTypes):
			self.checkList.Check(idx, itemType in enabled)
		if self._itemTypes:
			self.checkList.SetSelection(0)

		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.upBtn = buttons.addButton(self, label=strings.tr("moveUpBtn"))
		self.downBtn = buttons.addButton(self, label=strings.tr("moveDownBtn"))
		self.defaultsBtn = buttons.addButton(self, label=strings.tr("restoreDefaultsBtn"))
		sHelper.addItem(buttons)
		self.upBtn.Bind(wx.EVT_BUTTON, lambda evt: self._move(-1))
		self.downBtn.Bind(wx.EVT_BUTTON, lambda evt: self._move(1))
		self.defaultsBtn.Bind(wx.EVT_BUTTON, self._onDefaults)

		# --- ตัวเลือก ---
		self.overrideCheckbox = sHelper.addItem(
			wx.CheckBox(self, label=strings.tr("overrideElementsListCheckbox"))
		)
		self.overrideCheckbox.SetValue(cat.getOverrideElementsList())
		self.blockGesturesCheckbox = sHelper.addItem(
			wx.CheckBox(self, label=strings.tr("blockOtherGesturesCheckbox"))
		)
		self.blockGesturesCheckbox.SetValue(cat.getBlockOtherGestures())

		# --- ปุ่มลัดที่ชนกับส่วนเสริมอื่น (แสดงเฉพาะเมื่อพบ) ---
		# ใช้ช่องข้อความแบบอ่านอย่างเดียว เพื่อให้กด Tab ไปถึงและ NVDA อ่านรายละเอียดได้
		self._conflicts = conflicts.findConflicts(self.plugin) if self.plugin is not None else []
		self.conflictsText = None
		self.fixConflictsBtn = None
		if self._conflicts:
			sHelper.addItem(wx.StaticText(self, label=strings.tr("conflictsLabel")))
			self.conflictsText = sHelper.addItem(
				wx.TextCtrl(
					self,
					value="\n".join(self._conflictLines()),
					style=wx.TE_MULTILINE | wx.TE_READONLY,
					size=self.scaleSize((420, 60)),
				),
				flag=wx.EXPAND,
			)
			self.fixConflictsBtn = sHelper.addItem(wx.Button(self, label=strings.tr("fixConflictsBtn")))
			self.fixConflictsBtn.Bind(wx.EVT_BUTTON, self._onFixConflicts)

	# --- การจัดลำดับหมวดหมู่ ---

	def _move(self, step):
		sel = self.checkList.GetSelection()
		if sel == wx.NOT_FOUND:
			return
		newIndex = sel + step
		if newIndex < 0 or newIndex >= len(self._itemTypes):
			return
		checkedStates = [self.checkList.IsChecked(i) for i in range(len(self._itemTypes))]
		self._itemTypes[sel], self._itemTypes[newIndex] = self._itemTypes[newIndex], self._itemTypes[sel]
		checkedStates[sel], checkedStates[newIndex] = checkedStates[newIndex], checkedStates[sel]
		self._refreshList(checkedStates)
		self.checkList.SetSelection(newIndex)
		self.checkList.SetFocus()

	def _refreshList(self, checkedStates):
		self.checkList.Set([cat.getLabel(i) for i in self._itemTypes])
		for idx, checked in enumerate(checkedStates):
			self.checkList.Check(idx, checked)

	def _onDefaults(self, evt):
		defaults = list(cat.DEFAULT_ENABLED)
		self._itemTypes = defaults + [i for i in cat.MASTER_ORDER if i not in defaults]
		self._refreshList([itemType in defaults for itemType in self._itemTypes])
		if self._itemTypes:
			self.checkList.SetSelection(0)
		self.checkList.SetFocus()
		ui.message(strings.tr("restoredDefaults"))

	# --- ปุ่มลัดที่ชนกัน ---

	def _conflictLines(self):
		return [
			strings.tr("conflictLine", shortcut=c["gestureText"], addon=c["addon"], command=c["command"])
			for c in self._conflicts
		]

	def _onFixConflicts(self, evt):
		"""ถอดปุ่มลัดที่ชนกันออกจากส่วนเสริมอื่น หลังจากผู้ใช้ยืนยันแล้วเท่านั้น"""
		if not compat.confirm(
			strings.tr("fixConflictsConfirm", lines="\n".join(self._conflictLines())),
			strings.tr("messageBoxTitle"),
			self,
		):
			return
		if not conflicts.fixConflicts(self._conflicts):
			ui.message(strings.tr("conflictsFixFailed"))
			return
		self._conflicts = []
		# ไม่ซ่อนส่วนนี้ (กันโฟกัสหาย) แต่เปลี่ยนข้อความเป็นผลลัพธ์ แล้วปิดปุ่มหลังย้ายโฟกัสออกไปแล้ว
		self.conflictsText.SetValue(strings.tr("conflictsFixed"))
		self.conflictsText.SetFocus()
		self.fixConflictsBtn.Disable()
		ui.message(strings.tr("conflictsFixed"))

	# --- บันทึก ---

	def isValid(self):
		if not any(self.checkList.IsChecked(i) for i in range(len(self._itemTypes))):
			compat.alert(strings.tr("needAtLeastOneCategory"), strings.tr("messageBoxTitle"), self)
			self.checkList.SetFocus()
			return False
		return super().isValid()

	def onSave(self):
		cat.setEnabledCategories([
			itemType for idx, itemType in enumerate(self._itemTypes) if self.checkList.IsChecked(idx)
		])
		cat.setOverrideElementsList(self.overrideCheckbox.GetValue())
		cat.setBlockOtherGestures(self.blockGesturesCheckbox.GetValue())
		strings.setLang("th" if self.languageChoice.GetSelection() == 1 else "en")
		# ชื่อหมวดในรายการหมวดของการตั้งค่า NVDA ใช้ภาษาใหม่ตั้งแต่ครั้งถัดไปที่เปิด
		self.refreshTitle()
