# -*- coding: utf-8 -*-
# Web Rotor add-on for NVDA
# เว็บโรเตอร์: เมนูหมุนสำหรับสำรวจองค์ประกอบของหน้าเว็บอย่างรวดเร็ว

import wx
import globalPluginHandler
import api
import ui
import gui
import browseMode
from gui import settingsDialogs
from scriptHandler import script
from logHandler import log

from . import categories
from . import conflicts
from . import strings
from .rotorDialog import RotorDialog
from .settingsPanel import WebRotorSettingsPanel

# กันไม่ให้เปิดหน้าต่างโรเตอร์ซ้อนกันหลายบาน
_activeDialog = None


def _isRotorOpen():
	dlg = _activeDialog
	if dlg is None:
		return False
	try:
		return bool(dlg) and not dlg._closeHandled
	except Exception:
		return False


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "Web Rotor"

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		categories.registerConfig()
		self._applyLanguage()

		# หน้าตั้งค่าเป็นหมวดหนึ่งในการตั้งค่าของ NVDA (NVDA > ตั้งค่า > การตั้งค่า > Web Rotor) ตามแนวทางของ NVDA
		WebRotorSettingsPanel.plugin = self
		if WebRotorSettingsPanel not in settingsDialogs.NVDASettingsDialog.categoryClasses:
			settingsDialogs.NVDASettingsDialog.categoryClasses.append(WebRotorSettingsPanel)

		# ตรวจปุ่มลัดที่ชนกับส่วนเสริมอื่น หลังจาก NVDA โหลดส่วนเสริมครบทุกตัวแล้ว
		# (wx.CallAfter ทำงานเมื่อ main loop เริ่ม จากนั้นรออีกเล็กน้อยให้ NVDA พูดข้อความเริ่มต้นเสร็จก่อน)
		self._conflictTimer = None
		wx.CallAfter(self._scheduleConflictCheck)

	def terminate(self, *args, **kwargs):
		if self._conflictTimer is not None:
			try:
				self._conflictTimer.Stop()
			except Exception:
				pass
			self._conflictTimer = None
		try:
			settingsDialogs.NVDASettingsDialog.categoryClasses.remove(WebRotorSettingsPanel)
		except ValueError:
			pass
		if WebRotorSettingsPanel.plugin is self:
			WebRotorSettingsPanel.plugin = None
		super().terminate(*args, **kwargs)

	@classmethod
	def _applyLanguage(cls):
		"""ตั้งคำอธิบายคำสั่ง (แสดงใน Input gestures) และชื่อหมวดตั้งค่า ตามภาษาที่ผู้ใช้เลือกในเว็บโรเตอร์"""
		cls.script_openWebRotor.__doc__ = strings.tr("docOpenWebRotor")
		cls.script_openWebRotorSettings.__doc__ = strings.tr("docOpenWebRotorSettings")
		cls.script_elementsListOrRotor.__doc__ = strings.tr("docElementsListOrRotor")
		WebRotorSettingsPanel.refreshTitle()

	# --- ปุ่มลัดที่ชนกับส่วนเสริมอื่น ---

	def _scheduleConflictCheck(self):
		try:
			self._conflictTimer = wx.CallLater(8000, self._checkConflictsAtStartup)
		except Exception:
			log.debugWarning("Web Rotor: ตั้งเวลาตรวจปุ่มลัดที่ชนกันไม่สำเร็จ", exc_info=True)

	def _checkConflictsAtStartup(self):
		"""แจ้งผู้ใช้หนึ่งครั้งเมื่อพบส่วนเสริมอื่นใช้ปุ่มลัดเดียวกับเว็บโรเตอร์
		จะไม่แจ้งซ้ำถ้าชุดปุ่มที่ชนกันยังเหมือนเดิม และไม่แก้อะไรเองโดยผู้ใช้ไม่ได้สั่ง (กฎข้อ 9)
		"""
		self._conflictTimer = None
		try:
			found = conflicts.findConflicts(self)
			sig = conflicts.signature(found)
			if found:
				log.warning("Web Rotor: ปุ่มลัดชนกับส่วนเสริมอื่น: %s" % sig)
			if sig == categories.getNotifiedConflicts():
				return
			categories.setNotifiedConflicts(sig)
			if not found:
				return
			keys = []
			addons = []
			for c in found:
				if c["gestureText"] not in keys:
					keys.append(c["gestureText"])
				if c["addon"] not in addons:
					addons.append(c["addon"])
			ui.message(strings.tr("conflictStartup", keys=", ".join(keys), addons=", ".join(addons)))
		except Exception:
			log.debugWarning("Web Rotor: ตรวจปุ่มลัดที่ชนกันไม่สำเร็จ", exc_info=True)

	# --- ตัวช่วย ---

	def _getBrowseModeTreeInterceptor(self):
		focusObj = api.getFocusObject()
		treeInterceptor = getattr(focusObj, "treeInterceptor", None)
		if not isinstance(treeInterceptor, browseMode.BrowseModeDocumentTreeInterceptor):
			return None
		return treeInterceptor

	def _refocusOpenRotor(self):
		"""ถ้าหน้าต่างโรเตอร์เปิดอยู่แล้ว ให้ย้ายโฟกัสกลับไปที่รายการ (NVDA จะอ่านหมวดและรายการปัจจุบัน)
		แทนการเปิดซ้อนหรือเงียบไปเฉยๆ เมื่อผู้ใช้กดปุ่มเปิดซ้ำขณะโรเตอร์เปิดอยู่
		"""
		if not _isRotorOpen():
			return False
		dlg = _activeDialog
		log.debug("Web Rotor: โรเตอร์เปิดอยู่แล้ว ย้ายโฟกัสกลับไปที่รายการ")

		def refocus():
			try:
				dlg.Raise()
				dlg._focusCurrentList()
			except Exception:
				log.debugWarning("Web Rotor: ย้ายโฟกัสกลับไปที่โรเตอร์ไม่สำเร็จ", exc_info=True)

		wx.CallAfter(refocus)
		return True

	def _shouldHandleElementsList(self):
		"""NVDA+F7 เป็นของเว็บโรเตอร์เฉพาะเมื่อผู้ใช้เปิดตัวเลือกนี้ และอยู่ในโหมดเรียกดูของหน้าเว็บ
		(หรือโรเตอร์เปิดอยู่แล้ว) กรณีอื่นทั้งหมดต้องเป็นพฤติกรรมเดิมของ NVDA (กฎข้อ 4)
		"""
		if not categories.getOverrideElementsList():
			return False
		if _isRotorOpen():
			return True
		treeInterceptor = self._getBrowseModeTreeInterceptor()
		return treeInterceptor is not None and not treeInterceptor.passThrough

	def getScript(self, gesture):
		"""คืน None สำหรับ NVDA+F7 เมื่อเว็บโรเตอร์ไม่ควรรับปุ่มนี้
		NVDA จะหาคำสั่งต่อในลำดับถัดไปเอง เช่น Elements List ของโหมดเรียกดู (รวมถึงในโหมดโฟกัส)
		หรือของ Microsoft Excel ซึ่งเป็นคำสั่งของ NVDAObject ไม่ใช่ของโหมดเรียกดู
		(1.8.2 และก่อนหน้ารับ NVDA+F7 ไว้เสมอ ทำให้ NVDA+F7 ใน Excel ไม่ทำงาน)
		"""
		func = super().getScript(gesture)
		if func is not None and getattr(func, "__func__", None) is GlobalPlugin.script_elementsListOrRotor:
			try:
				if not self._shouldHandleElementsList():
					return None
			except Exception:
				log.debugWarning("Web Rotor: ตรวจเงื่อนไข NVDA+F7 ไม่สำเร็จ ปล่อยให้ NVDA จัดการ", exc_info=True)
				return None
		return func

	# --- คำสั่ง ---

	@script(gesture="kb:control+windows+u")
	def script_openWebRotor(self, gesture):
		global _activeDialog

		log.debug("Web Rotor: ผู้ใช้เรียกเปิดเว็บโรเตอร์")
		if self._refocusOpenRotor():
			return
		treeInterceptor = self._getBrowseModeTreeInterceptor()
		if treeInterceptor is None:
			ui.message(strings.tr("notBrowseMode"))
			return
		if treeInterceptor.passThrough:
			ui.message(strings.tr("inFocusMode"))
			return

		if _activeDialog is not None:
			try:
				_activeDialog.Close()
			except Exception:
				pass
			_activeDialog = None

		def run():
			global _activeDialog
			gui.mainFrame.prePopup()

			def onClosed():
				global _activeDialog
				_activeDialog = None
				gui.mainFrame.postPopup()

			try:
				dlg = RotorDialog(gui.mainFrame, treeInterceptor, onClosedCallback=onClosed)
			except Exception:
				# สร้างหน้าต่างไม่สำเร็จ onClosed จะไม่ถูกเรียก จึงต้องเรียก postPopup ที่นี่ให้สมดุล (กฎข้อ 1)
				log.error("Web Rotor: เปิดหน้าต่างโรเตอร์ไม่สำเร็จ", exc_info=True)
				_activeDialog = None
				gui.mainFrame.postPopup()
				return
			_activeDialog = dlg
			dlg.Show()

		wx.CallAfter(run)

	@script(gesture="kb:control+windows+shift+u")
	def script_openWebRotorSettings(self, gesture):
		# ใช้กลไกมาตรฐานของ NVDA: เปิดหน้าต่างการตั้งค่า NVDA ที่หมวด Web Rotor
		# NVDA จัดการ prePopup/postPopup และกรณีหน้าต่างตั้งค่าเปิดอยู่แล้วให้เอง
		wx.CallAfter(
			gui.mainFrame.popupSettingsDialog,
			settingsDialogs.NVDASettingsDialog,
			WebRotorSettingsPanel,
		)

	@script(gesture="kb:NVDA+f7")
	def script_elementsListOrRotor(self, gesture):
		# getScript() กรองไว้แล้ว: มาถึงตรงนี้ได้เฉพาะเมื่อผู้ใช้เลือกให้ NVDA+F7 เปิดเว็บโรเตอร์
		# และอยู่ในโหมดเรียกดู (หรือโรเตอร์เปิดอยู่แล้ว)
		log.debug("Web Rotor: NVDA+F7 เปิดเว็บโรเตอร์แทน Elements List ตามที่ผู้ใช้ตั้งค่า")
		self.script_openWebRotor(gesture)
