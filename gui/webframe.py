"""A web page inside a Tk frame: Microsoft's WebView2 (Edge) control, from the DLLs that pywebview ships.
Creating one raises if WebView2 can't be used here; the caller then opens a normal Edge window instead."""
import ctypes
import os
import tkinter as tk
from ctypes import wintypes

from core import paths


class WebFrame(tk.Frame):
    def __init__(self, parent, failed, bg="black"):
        """failed(): called later if the page area couldn't start after all (e.g. ClipCrop.exe and ClipCrop.bat open at
        once can't share the browser folder). It runs inside Tk's own event handling, so it must not touch Tk."""
        super().__init__(parent, bg=bg)
        ctypes.windll.ole32.CoInitializeEx(None, 2)  # single-threaded COM, before .NET picks the other kind
        import clr
        import webview
        lib = os.path.join(os.path.dirname(webview.__file__), "lib")
        for dll in ("System.Windows.Forms", os.path.join(lib, "Microsoft.Web.WebView2.Core.dll"),
                    os.path.join(lib, "Microsoft.Web.WebView2.WinForms.dll")):
            clr.AddReference(dll)
        from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2
        from System import Uri

        self._uri, self.view = Uri, WebView2()
        props = CoreWebView2CreationProperties()
        props.UserDataFolder = os.path.join(paths.APPDATA, "webview")
        props.AdditionalBrowserArguments = "--autoplay-policy=no-user-gesture-required"  # the click was in Tk; the same for every
        # page area, they share that folder
        self.view.CreationProperties = props
        self.view.CoreWebView2InitializationCompleted += lambda s, e: None if e.IsSuccess else failed()
        self.update_idletasks()
        set_parent = ctypes.windll.user32.SetParent
        set_parent.argtypes, set_parent.restype = (wintypes.HWND, wintypes.HWND), wintypes.HWND
        set_parent(self.view.Handle.ToInt64(), self.winfo_id())
        # after the page had the keyboard, Windows doesn't give it back to Tk by itself
        top = self.winfo_toplevel()
        top.bind("<Button-1>", lambda e: ctypes.windll.user32.SetFocus(int(top.wm_frame(), 16)), add="+")
        self.bind("<Configure>", lambda e: self.view.SetBounds(0, 0, e.width, e.height))
        self.bind("<Destroy>", lambda e: self.view.Dispose())

    def go(self, url):
        self.view.Source = self._uri(url)
