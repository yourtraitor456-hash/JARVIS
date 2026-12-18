"""sim/gmail_mock.py
Lightweight local Tkinter desktop Gmail simulator for deterministic UIA timing tests.
- 2.5s "Loading Gmail..." splash screen
- Shows "Compose" button; clicking waits 0.8s
- Staggers To, Subject, and Message Body inputs with real accessible names
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class GmailMockApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Gmail Simulator - Mock Edge Window")
        self.root.geometry("760x540+160+120")
        self.root.configure(bg="#F8FAFC")

        self.container = tk.Frame(root, bg="#F8FAFC", padx=24, pady=24)
        self.container.pack(fill="both", expand=True)

        self.splash_label = tk.Label(
            self.container,
            text="Loading Gmail...",
            font=("Segoe UI", 16, "bold"),
            bg="#F8FAFC",
            fg="#0F172A",
        )
        self.splash_label.pack(expand=True)

        # 2.5s simulated network + hydration splash
        self.root.after(2500, self._show_inbox)

    def _show_inbox(self) -> None:
        self.splash_label.destroy()

        header = tk.Frame(self.container, bg="#F8FAFC")
        header.pack(fill="x", pady=(0, 16))

        tk.Label(
            header,
            text="Inbox (Mock)",
            font=("Segoe UI", 15, "bold"),
            bg="#F8FAFC",
            fg="#0F172A",
        ).pack(side="left")

        self.compose_btn = tk.Button(
            header,
            text="Compose",
            name="compose",
            font=("Segoe UI", 11, "bold"),
            bg="#1D4ED8",
            fg="#FFFFFF",
            padx=18,
            pady=8,
            command=self._on_compose_clicked,
        )
        self.compose_btn.pack(side="right")

        self.status_lbl = tk.Label(
            self.container,
            text="Ready. Waiting for Compose action.",
            font=("Segoe UI", 10),
            bg="#F8FAFC",
            fg="#475569",
        )
        self.status_lbl.pack(anchor="w", pady=(8, 12))

    def _on_compose_clicked(self) -> None:
        self.compose_btn.config(state="disabled")
        self.status_lbl.config(text="Opening compose modal (0.8s)...")
        self.root.after(800, self._render_compose_modal)

    def _render_compose_modal(self) -> None:
        self.status_lbl.config(text="Compose modal active. Rendering fields...")
        self.modal = tk.Frame(
            self.container,
            bg="#FFFFFF",
            highlightbackground="#CBD5E1",
            highlightthickness=1,
            padx=16,
            pady=16,
        )
        self.modal.pack(fill="both", expand=True)

        # Render fields staggered to catch race conditions in blind-sleep bots
        self.root.after(120, self._add_to_field)
        self.root.after(260, self._add_subject_field)
        self.root.after(420, self._add_body_field)

    def _add_to_field(self) -> None:
        ttk.Label(self.modal, text="To").pack(anchor="w")
        self.to_entry = ttk.Entry(self.modal, name="to")
        self.to_entry.pack(fill="x", pady=(2, 10))

    def _add_subject_field(self) -> None:
        ttk.Label(self.modal, text="Subject").pack(anchor="w")
        self.subject_entry = ttk.Entry(self.modal, name="subject")
        self.subject_entry.pack(fill="x", pady=(2, 10))

    def _add_body_field(self) -> None:
        ttk.Label(self.modal, text="Message Body").pack(anchor="w")
        self.body_text = tk.Text(self.modal, name="message_body", height=8)
        self.body_text.pack(fill="both", expand=True, pady=(2, 8))


def main() -> None:
    root = tk.Tk()
    GmailMockApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
