# -*- coding: utf-8 -*-
# Web Rotor add-on for NVDA
# ชั้นความเข้ากันได้กับ NVDA หลายรุ่น (2023.2 ถึง 2027.x)
# - เรียก Windows API แบบปลอดภัยกับ NVDA 64 บิต (2026.1 ขึ้นไป)
# - กล่องข้อความแบบใหม่ gui.message.MessageDialog (2025.1 ขึ้นไป) และสำรองด้วย gui.messageBox
# - รายการช่องติ๊กที่ NVDA อ่านสถานะได้ (กฎข้อ 8)
# ทุกจุดที่ต่างกันระหว่างรุ่น NVDA ให้รวมไว้ในไฟล์นี้ ส่วนอื่นของส่วนเสริมไม่ต้องรู้ว่ารันบนรุ่นไหน

import ctypes
from ctypes import wintypes

import wx
import gui
from logHandler import log

MAPVK_VK_TO_CHAR = 2

# ---------------------------------------------------------------------------
# Windows API
# NVDA ตั้งแต่ 2026.1 เป็นโปรแกรม 64 บิต ค่า HWND/HKL เป็นตัวชี้ขนาด 64 บิต
# การเรียกผ่าน ctypes.windll โดยไม่กำหนด restype/argtypes จะตัดค่าเหลือ 32 บิตและอาจผิดพลาด
# จึงใช้ winBindings.user32 ของ NVDA (มีชนิดข้อมูลถูกต้อง) ถ้ามี และสำรองด้วยต้นแบบฟังก์ชันของเราเอง
# (สร้าง WinDLL แยกของเราเอง ไม่แก้ ctypes.windll.user32 ที่ใช้ร่วมกับ NVDA และส่วนเสริมอื่น)
# ---------------------------------------------------------------------------


def _loadUser32():
	try:
		from winBindings import user32 as nvdaUser32

		funcs = (
			nvdaUser32.GetForegroundWindow,
			nvdaUser32.GetKeyboardLayout,
			nvdaUser32.MapVirtualKeyEx,
		)
		return funcs
	except Exception:
		pass
	try:
		dll = ctypes.WinDLL("user32")
	except Exception:
		# ไม่ได้รันบน Windows (เช่น ตรวจไวยากรณ์บน Linux)
		return None
	HKL = wintypes.HANDLE
	getForegroundWindow = dll.GetForegroundWindow
	getForegroundWindow.restype = wintypes.HWND
	getForegroundWindow.argtypes = ()
	getKeyboardLayout = dll.GetKeyboardLayout
	getKeyboardLayout.restype = HKL
	getKeyboardLayout.argtypes = (wintypes.DWORD,)
	mapVirtualKeyEx = dll.MapVirtualKeyExW
	mapVirtualKeyEx.restype = wintypes.UINT
	mapVirtualKeyEx.argtypes = (wintypes.UINT, wintypes.UINT, HKL)
	return (getForegroundWindow, getKeyboardLayout, mapVirtualKeyEx)


_user32 = _loadUser32()


def getForegroundWindow():
	"""คืน HWND ของหน้าต่างที่อยู่ด้านหน้า (int) หรือ None ถ้าหาไม่ได้"""
	if _user32 is None:
		return None
	try:
		hwnd = _user32[0]()
		return int(hwnd) if hwnd else None
	except Exception:
		return None


def layoutCharForKey(vkCode):
	"""คืนตัวอักษรของปุ่มตามแป้นพิมพ์ที่ใช้อยู่ขณะนี้ (เช่น ปุ่ม S บนแป้นไทย = "ห") หรือ None
	ใช้เป็นทางสำรองเมื่อ wx ไม่ได้ส่งค่า Unicode ของปุ่มมาให้ขณะกด Alt
	หน้าต่างโรเตอร์เป็นของ NVDA เอง แป้นพิมพ์ของ thread ปัจจุบัน (0) จึงเป็นแป้นที่ผู้ใช้กำลังใช้ในหน้าต่างนี้
	"""
	if _user32 is None or not vkCode:
		return None
	try:
		layout = _user32[1](0)
		value = _user32[2](vkCode, MAPVK_VK_TO_CHAR, layout) & 0xFFFF
		if value:
			return chr(value)
	except Exception:
		log.debugWarning("Web Rotor: หาตัวอักษรตามแป้นพิมพ์ไม่สำเร็จ", exc_info=True)
	return None


# ---------------------------------------------------------------------------
# กล่องข้อความ
# gui.messageBox ถูกประกาศเลิกใช้ตั้งแต่ NVDA 2025.1 ให้ใช้ gui.message.MessageDialog แทน
# ---------------------------------------------------------------------------

try:
	from gui.message import MessageDialog as _MessageDialog, ReturnCode as _ReturnCode
except Exception:
	_MessageDialog = None
	_ReturnCode = None


def alert(message, caption, parent=None):
	"""แสดงกล่องข้อความที่มีปุ่ม OK ปุ่มเดียว (รอจนผู้ใช้ปิด)"""
	if _MessageDialog is not None:
		_MessageDialog.alert(message, caption, parent)
		return
	gui.messageBox(message, caption, wx.OK | wx.ICON_WARNING, parent)


def confirm(message, caption, parent=None):
	"""ถามยืนยัน คืน True เมื่อผู้ใช้ตอบตกลง"""
	if _MessageDialog is not None:
		return _MessageDialog.confirm(message, caption, parent) == _ReturnCode.OK
	return gui.messageBox(message, caption, wx.OK | wx.CANCEL | wx.ICON_QUESTION, parent) == wx.OK


# ---------------------------------------------------------------------------
# รายการช่องติ๊ก (กฎข้อ 8): wx.CheckListBox ตรงๆ NVDA อ่านสถานะเลือก/ไม่เลือกไม่ได้
# ---------------------------------------------------------------------------

try:
	from gui.nvdaControls import CustomCheckListBox as CheckListBox
except Exception:
	CheckListBox = wx.CheckListBox
