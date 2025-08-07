#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Moniteur en temps réel pour le système de sous-titrage
Affiche les statistiques et la progression en direct
"""

import json
import time
import os
import sys
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import curses
from collections import deque

class RealtimeMonitor:
    """Moniteur temps réel avec interface curses."""
    
    def __init__(self, state_file: str = "processing_state.json", 
                 log_file: Optional[str] = None):
        self.state_file = Path(state_file)
        self.log_file = Path(log_file) if log_file else self._find_latest_log()
        self.history = deque(maxlen=60)  # 60 points d'historique
        self.start_time = time.time()
    
    def _find_latest_log(self) -> Optional[Path]:
        """Trouve le fichier de log le plus récent."""
        log_dir = Path("logs")
        if not log_dir.exists():
            return None
        
        logs = list(log_dir.glob("emanet_*.log"))
        if not logs:
            return None
        
        return max(logs, key=lambda x: x.stat().st_mtime)
    
    def load_state(self) -> Dict:
        """Charge l'état actuel."""
        if not self.state_file.exists():
            return {}
        
        try:
            with open(self.state_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}
    
    def get_recent_logs(self, n: int = 10) -> List[str]:
        """Récupère les N dernières lignes du log."""
        if not self.log_file or not self.log_file.exists():
            return []
        
        try:
            # Utiliser tail pour efficacité
            import subprocess
            result = subprocess.run(
                ['tail', '-n', str(n), str(self.log_file)],
                capture_output=True,
                text=True
            )
            return result.stdout.strip().split('\n') if result.stdout else []
        except:
            # Fallback Python
            with open(self.log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                return [line.strip() for line in lines[-n:]]
    
    def calculate_eta(self, state: Dict) -> Optional[str]:
        """Calcule le temps restant estimé."""
        stats = state.get('statistics', {})
        total = stats.get('total', 0)
        completed = stats.get('completed', 0)
        
        if total == 0 or completed == 0:
            return None
        
        elapsed = time.time() - self.start_time
        rate = completed / elapsed  # vidéos par seconde
        remaining = total - completed
        
        if rate > 0:
            eta_seconds = remaining / rate
            eta = timedelta(seconds=int(eta_seconds))
            return str(eta)
        
        return None
    
    def format_bytes(self, bytes_val: float) -> str:
        """Formate les bytes en unité lisible."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_val < 1024.0:
                return f"{bytes_val:.1f}{unit}"
            bytes_val /= 1024.0
        return f"{bytes_val:.1f}TB"
    
    def draw_progress_bar(self, win, y: int, x: int, width: int, 
                         progress: float, label: str = ""):
        """Dessine une barre de progression."""
        filled = int(width * progress)
        empty = width - filled
        
        bar = f"[{'█' * filled}{'░' * empty}] {progress*100:.1f}%"
        if label:
            bar = f"{label}: {bar}"
        
        try:
            win.addstr(y, x, bar[:width])
        except:
            pass
    
    def draw_interface(self, stdscr):
        """Dessine l'interface complète."""
        curses.curs_set(0)  # Cache le curseur
        stdscr.nodelay(1)   # Non-bloquant
        stdscr.timeout(1000)  # Refresh chaque seconde
        
        # Couleurs
        curses.start_color()
        curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
        curses.init_pair(2, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        curses.init_pair(3, curses.COLOR_RED, curses.COLOR_BLACK)
        curses.init_pair(4, curses.COLOR_CYAN, curses.COLOR_BLACK)
        
        while True:
            try:
                # Clear
                stdscr.clear()
                height, width = stdscr.getmaxyx()
                
                # Charger l'état
                state = self.load_state()
                if not state:
                    stdscr.addstr(height//2, width//2-10, "Aucun état trouvé")
                    stdscr.refresh()
                    time.sleep(1)
                    continue
                
                # Header
                title = "🔥 EMANET SUBTITLES - MONITEUR TEMPS RÉEL 🔥"
                stdscr.addstr(0, (width - len(title))//2, title, curses.A_BOLD)
                stdscr.addstr(1, 0, "="*width)
                
                # Statistiques principales
                stats = state.get('statistics', {})
                y = 3
                
                # Vue d'ensemble
                stdscr.addstr(y, 2, "📊 VUE D'ENSEMBLE", curses.A_BOLD | curses.color_pair(4))
                y += 2
                
                total = stats.get('total', 0)
                completed = stats.get('completed', 0)
                failed = stats.get('failed', 0)
                skipped = stats.get('skipped', 0)
                
                # Progression globale
                if total > 0:
                    progress = completed / total
                    self.draw_progress_bar(stdscr, y, 2, width-4, progress, "Progression")
                    y += 2
                
                # Stats détaillées
                col1 = 2
                col2 = width // 2
                
                stdscr.addstr(y, col1, f"Total: {total}")
                stdscr.addstr(y, col2, f"Complétés: {completed}", curses.color_pair(1))
                y += 1
                
                stdscr.addstr(y, col1, f"Échoués: {failed}", curses.color_pair(3) if failed > 0 else 0)
                stdscr.addstr(y, col2, f"Ignorés: {skipped}", curses.color_pair(2) if skipped > 0 else 0)
                y += 2
                
                # Phase 2 Stats
                if 'with_diarization' in stats:
                    stdscr.addstr(y, col1, f"Avec diarisation: {stats.get('with_diarization', 0)}")
                    stdscr.addstr(y, col2, f"Locuteurs détectés: {stats.get('total_speakers_detected', 0)}")
                    y += 1
                
                # Coûts
                costs = state.get('cost_tracking', {})
                if costs:
                    y += 1
                    stdscr.addstr(y, 2, "💰 COÛTS", curses.A_BOLD | curses.color_pair(4))
                    y += 2
                    
                    total_tokens = costs.get('total_tokens', 0)
                    cheap_tokens = costs.get('cheap_model_tokens', 0)
                    expensive_tokens = costs.get('expensive_model_tokens', 0)
                    estimated_cost = costs.get('estimated_cost_usd', 0)
                    
                    stdscr.addstr(y, col1, f"Tokens totaux: {total_tokens:,}")
                    stdscr.addstr(y, col2, f"Coût estimé: ${estimated_cost:.2f}")
                    y += 1
                    
                    if total_tokens > 0:
                        cheap_ratio = cheap_tokens / total_tokens
                        self.draw_progress_bar(stdscr, y, 2, width-4, cheap_ratio, 
                                             "Ratio économique")
                        y += 2
                
                # Vidéo en cours
                current_video = None
                for vid_id, vid_data in state.get('videos', {}).items():
                    if vid_data.get('status') in ['downloading', 'transcribing', 'translating']:
                        current_video = vid_data
                        break
                
                if current_video:
                    y += 1
                    stdscr.addstr(y, 2, "🎬 EN COURS", curses.A_BOLD | curses.color_pair(4))
                    y += 2
                    
                    title = current_video.get('title', 'Unknown')[:width-4]
                    status = current_video.get('status', 'unknown')
                    
                    stdscr.addstr(y, col1, f"Titre: {title}")
                    y += 1
                    stdscr.addstr(y, col1, f"Statut: {status}", curses.color_pair(2))
                    y += 2
                
                # ETA
                eta = self.calculate_eta(state)
                if eta:
                    stdscr.addstr(y, col1, f"⏱️  Temps restant estimé: {eta}")
                    y += 2
                
                # Logs récents
                if height - y > 10:
                    y += 1
                    stdscr.addstr(y, 2, "📜 LOGS RÉCENTS", curses.A_BOLD | curses.color_pair(4))
                    y += 2
                    
                    logs = self.get_recent_logs(min(5, height - y - 2))
                    for log in logs:
                        if y < height - 1:
                            # Coloration selon le type
                            color = 0
                            if 'ERROR' in log:
                                color = curses.color_pair(3)
                            elif 'WARNING' in log:
                                color = curses.color_pair(2)
                            elif 'INFO' in log:
                                color = curses.color_pair(1)
                            
                            stdscr.addstr(y, 2, log[:width-4], color)
                            y += 1
                
                # Footer
                footer = "Appuyez sur 'q' pour quitter | 'r' pour rafraîchir"
                stdscr.addstr(height-1, (width - len(footer))//2, footer, curses.A_DIM)
                
                # Refresh
                stdscr.refresh()
                
                # Gestion des touches
                key = stdscr.getch()
                if key == ord('q'):
                    break
                elif key == ord('r'):
                    continue
                
                time.sleep(1)
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                # En cas d'erreur, afficher et continuer
                try:
                    stdscr.addstr(height//2, 2, f"Erreur: {str(e)[:width-4]}")
                    stdscr.refresh()
                    time.sleep(2)
                except:
                    break
    
    def run(self):
        """Lance le moniteur."""
        try:
            curses.wrapper(self.draw_interface)
        except KeyboardInterrupt:
            print("\n👋 Arrêt du moniteur")
        except Exception as e:
            print(f"\n❌ Erreur: {e}")

def main():
    """Fonction principale."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Moniteur temps réel Emanet Subtitles")
    parser.add_argument('--state', default='processing_state.json',
                       help='Fichier d\'état à monitorer')
    parser.add_argument('--log', help='Fichier de log spécifique')
    
    args = parser.parse_args()
    
    # Vérifier que le fichier d'état existe
    if not Path(args.state).exists():
        print(f"❌ Fichier d'état non trouvé: {args.state}")
        print("   Assurez-vous que le script principal est en cours d'exécution")
        sys.exit(1)
    
    # Lancer le moniteur
    monitor = RealtimeMonitor(args.state, args.log)
    monitor.run()

if __name__ == "__main__":
    main()
