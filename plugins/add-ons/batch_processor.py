"""
Batch Processor - UI Add-on
Process multiple CSV files in a directory

Author: Sefy Levy
Category: UI Add-on
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv
from pathlib import Path

PLUGIN_INFO = {
    'id': 'batch_processor',
        "name": "Batch Processor",
    "field": "GIS & Spatial Science",
    'category': 'add-ons',
    'icon': '📁',
    'version': '2.5',
    'requires': [],
    'description': 'Process multiple CSV files in a directory at once'
}


class BatchProcessorPlugin:
    """Batch processor add-on"""
    
    def __init__(self, parent_app):
        self.app = parent_app
    
    def show(self):
        """Show batch processing dialog"""
        window = tk.Toplevel(self.app.root)
        window.title("Batch Processor")
        window.geometry("500x300")
        
        # Header
        ttk.Label(window, text="📁 Batch Process Directory", 
                 font=("Arial", 14, "bold")).pack(pady=10)
        
        ttk.Label(window, text="Select a directory containing CSV files to process",
                 font=("Arial", 10)).pack(pady=5)
        
        # Directory selection
        dir_frame = ttk.Frame(window)
        dir_frame.pack(pady=20, padx=20, fill="x")
        
        self.dir_label = ttk.Label(dir_frame, text="No directory selected", 
                                   foreground="gray")
        self.dir_label.pack()
        
        ttk.Button(dir_frame, text="Select Directory", 
                  command=lambda: self.select_directory(window)).pack(pady=10)
        
        # Options
        options_frame = ttk.LabelFrame(window, text="Options", padding=10)
        options_frame.pack(pady=10, padx=20, fill="both")

        self.recursive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options_frame, text="Include subdirectories",
                       variable=self.recursive_var).pack(anchor="w")

        # Process button
        ttk.Button(window, text="Process Files", 
                  command=lambda: self.process_batch(window)).pack(pady=20)
    
    def select_directory(self, window):
        """Select directory to process"""
        directory = filedialog.askdirectory(title="Select Directory")
        if directory:
            self.selected_dir = directory
            self.dir_label.config(text=directory, foreground="black")
    
    open_window = show          # the Advanced menu looks for open_window

    def process_batch(self, window):
        """Process all CSV files in directory"""
        if not hasattr(self, 'selected_dir'):
            messagebox.showwarning("No Directory", "Please select a directory first!")
            return
        
        try:
            path = Path(self.selected_dir)
            pattern = "**/*.csv" if self.recursive_var.get() else "*.csv"
            csv_files = list(path.glob(pattern))
            
            if not csv_files:
                messagebox.showinfo("No Files", "No CSV files found in directory!")
                return
            
            # Process files
            rows, failed = [], []

            for csv_file in csv_files:
                try:
                    with open(csv_file, 'r', encoding='utf-8-sig', newline='') as f:
                        rows.extend([row for row in csv.DictReader(f) if row.get('Sample_ID')])
                except (OSError, UnicodeDecodeError, csv.Error) as e:
                    failed.append(f"{csv_file.name}: {e}")

            if rows:
                self.app.import_data_from_plugin(rows)

            messagebox.showinfo("Batch Processing Complete",
                f"✅ Processed {len(csv_files) - len(failed)} of {len(csv_files)} file(s)\n"
                f"Read {len(rows)} row(s) with a Sample_ID"
                + ("\n\nNot read:\n" + "\n".join(failed[:10]) if failed else ""))
            
            window.destroy()
            
        except Exception as e:
            messagebox.showerror("Error", f"Batch processing failed:\n{str(e)}")


def register_plugin(parent_app):
    """Register this add-on with the main application"""
    return BatchProcessorPlugin(parent_app)
