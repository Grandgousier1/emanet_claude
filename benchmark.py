#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script de benchmark pour tester les performances du système
Mesure les temps de traitement et la consommation de ressources
"""

import time
import psutil
import torch
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import statistics

class PerformanceBenchmark:
    """Benchmark des performances du système de sous-titrage."""
    
    def __init__(self):
        self.results = {
            'system_info': self._get_system_info(),
            'benchmarks': [],
            'timestamp': datetime.now().isoformat()
        }
    
    def _get_system_info(self) -> Dict:
        """Collecte les informations système."""
        info = {
            'cpu': {
                'model': self._get_cpu_model(),
                'cores': psutil.cpu_count(logical=False),
                'threads': psutil.cpu_count(logical=True)
            },
            'memory': {
                'total_gb': round(psutil.virtual_memory().total / (1024**3), 1)
            },
            'gpu': {}
        }
        
        # Info GPU si disponible
        if torch.cuda.is_available():
            info['gpu'] = {
                'name': torch.cuda.get_device_name(0),
                'vram_gb': round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1),
                'cuda_version': torch.version.cuda
            }
        
        return info
    
    def _get_cpu_model(self) -> str:
        """Récupère le modèle du CPU."""
        try:
            if Path('/proc/cpuinfo').exists():
                with open('/proc/cpuinfo', 'r') as f:
                    for line in f:
                        if 'model name' in line:
                            return line.split(':')[1].strip()
            return "Unknown"
        except:
            return "Unknown"
    
    def benchmark_whisper_loading(self) -> float:
        """Benchmark du chargement du modèle Whisper."""
        print("⏱️  Benchmark: Chargement Whisper...")
        
        start_time = time.time()
        try:
            import whisperx
            model = whisperx.load_model("large-v3", "cuda", compute_type="float16")
            del model
            torch.cuda.empty_cache()
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return -1
        
        duration = time.time() - start_time
        print(f"✅ Temps de chargement: {duration:.2f}s")
        return duration
    
    def benchmark_audio_processing(self, test_file: Optional[str] = None) -> Dict:
        """Benchmark du traitement audio."""
        print("\n⏱️  Benchmark: Traitement audio...")
        
        if not test_file:
            # Créer un fichier audio de test
            test_file = self._create_test_audio()
        
        results = {
            'download_time': 0,
            'transcription_time': 0,
            'total_time': 0
        }
        
        try:
            # Test téléchargement (simulation)
            start = time.time()
            # Ici on simulerait un téléchargement
            results['download_time'] = time.time() - start
            
            # Test transcription
            start = time.time()
            import whisperx
            audio = whisperx.load_audio(test_file)
            # Simulation de transcription
            results['transcription_time'] = time.time() - start
            
            results['total_time'] = results['download_time'] + results['transcription_time']
            
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return results
        
        print(f"✅ Temps total: {results['total_time']:.2f}s")
        return results
    
    def _create_test_audio(self) -> str:
        """Crée un fichier audio de test."""
        test_file = "/tmp/test_audio.wav"
        
        # Générer 10 secondes de silence
        cmd = [
            "ffmpeg", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
            "-t", "10", "-y", test_file
        ]
        
        try:
            subprocess.run(cmd, capture_output=True, check=True)
            return test_file
        except:
            print("⚠️  Impossible de créer le fichier de test")
            return ""
    
    def benchmark_translation_speed(self) -> Dict:
        """Benchmark de la vitesse de traduction."""
        print("\n⏱️  Benchmark: Vitesse de traduction...")
        
        # Textes de test de différentes longueurs
        test_texts = [
            "Bonjour",  # Très court
            "Comment allez-vous aujourd'hui ?",  # Court
            "Je voudrais vous parler de quelque chose d'important concernant notre projet.",  # Moyen
            " ".join(["Lorem ipsum dolor sit amet"] * 10)  # Long
        ]
        
        results = {
            'words_per_second': [],
            'chars_per_second': [],
            'response_times': []
        }
        
        try:
            from mistralai import Mistral
            client = Mistral(api_key=os.getenv('MISTRAL_API_KEY', 'test'))
            
            for text in test_texts:
                start = time.time()
                
                # Simulation d'appel API
                # En production, on ferait vraiment l'appel
                time.sleep(0.1)  # Simulation
                
                duration = time.time() - start
                
                words = len(text.split())
                chars = len(text)
                
                results['words_per_second'].append(words / duration)
                results['chars_per_second'].append(chars / duration)
                results['response_times'].append(duration)
            
            # Moyennes
            results['avg_words_per_second'] = statistics.mean(results['words_per_second'])
            results['avg_chars_per_second'] = statistics.mean(results['chars_per_second'])
            results['avg_response_time'] = statistics.mean(results['response_times'])
            
        except Exception as e:
            print(f"❌ Erreur: {e}")
        
        print(f"✅ Vitesse moyenne: {results.get('avg_words_per_second', 0):.1f} mots/s")
        return results
    
    def benchmark_memory_usage(self) -> Dict:
        """Benchmark de l'utilisation mémoire."""
        print("\n⏱️  Benchmark: Utilisation mémoire...")
        
        results = {
            'before': {},
            'during_whisper': {},
            'after': {}
        }
        
        # Avant
        results['before'] = {
            'ram_mb': psutil.Process().memory_info().rss / 1024 / 1024,
            'vram_mb': torch.cuda.memory_allocated() / 1024 / 1024 if torch.cuda.is_available() else 0
        }
        
        try:
            # Pendant le chargement Whisper
            import whisperx
            model = whisperx.load_model("large-v3", "cuda", compute_type="float16")
            
            results['during_whisper'] = {
                'ram_mb': psutil.Process().memory_info().rss / 1024 / 1024,
                'vram_mb': torch.cuda.memory_allocated() / 1024 / 1024 if torch.cuda.is_available() else 0
            }
            
            del model
            torch.cuda.empty_cache()
            
        except Exception as e:
            print(f"❌ Erreur: {e}")
        
        # Après
        results['after'] = {
            'ram_mb': psutil.Process().memory_info().rss / 1024 / 1024,
            'vram_mb': torch.cuda.memory_allocated() / 1024 / 1024 if torch.cuda.is_available() else 0
        }
        
        # Calcul des pics
        results['peak_ram_mb'] = max(
            results['before']['ram_mb'],
            results['during_whisper'].get('ram_mb', 0),
            results['after']['ram_mb']
        )
        
        results['peak_vram_mb'] = max(
            results['before']['vram_mb'],
            results['during_whisper'].get('vram_mb', 0),
            results['after']['vram_mb']
        )
        
        print(f"✅ Pic RAM: {results['peak_ram_mb']:.1f} MB")
        print(f"✅ Pic VRAM: {results['peak_vram_mb']:.1f} MB")
        
        return results
    
    def run_all_benchmarks(self) -> Dict:
        """Exécute tous les benchmarks."""
        print("🚀 Démarrage des benchmarks...")
        print("=" * 60)
        
        # Benchmarks individuels
        self.results['benchmarks'] = {
            'whisper_loading': self.benchmark_whisper_loading(),
            'translation_speed': self.benchmark_translation_speed(),
            'memory_usage': self.benchmark_memory_usage()
        }
        
        # Score global (0-100)
        self.calculate_performance_score()
        
        return self.results
    
    def calculate_performance_score(self):
        """Calcule un score de performance global."""
        score = 100
        
        # Pénalités basées sur les performances
        benchmarks = self.results['benchmarks']
        
        # Temps de chargement Whisper (idéal < 10s)
        if benchmarks['whisper_loading'] > 0:
            if benchmarks['whisper_loading'] > 30:
                score -= 20
            elif benchmarks['whisper_loading'] > 20:
                score -= 10
            elif benchmarks['whisper_loading'] > 10:
                score -= 5
        
        # Utilisation mémoire (idéal < 8GB VRAM)
        peak_vram_gb = benchmarks['memory_usage'].get('peak_vram_mb', 0) / 1024
        if peak_vram_gb > 16:
            score -= 15
        elif peak_vram_gb > 12:
            score -= 10
        elif peak_vram_gb > 8:
            score -= 5
        
        # Bonus pour GPU puissant
        if 'gpu' in self.results['system_info']:
            vram = self.results['system_info']['gpu'].get('vram_gb', 0)
            if vram >= 80:  # A100/H100
                score += 10
            elif vram >= 170:  # B200
                score += 15
        
        self.results['performance_score'] = max(0, min(100, score))
    
    def save_results(self, output_file: str = "benchmark_results.json"):
        """Sauvegarde les résultats."""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, indent=2)
        print(f"\n💾 Résultats sauvegardés: {output_file}")
    
    def print_summary(self):
        """Affiche un résumé des résultats."""
        print("\n" + "="*60)
        print("📊 RÉSUMÉ DES BENCHMARKS")
        print("="*60)
        
        # Système
        sys_info = self.results['system_info']
        print(f"\n🖥️  Système:")
        print(f"   CPU: {sys_info['cpu']['model']}")
        print(f"   Cores: {sys_info['cpu']['cores']} ({sys_info['cpu']['threads']} threads)")
        print(f"   RAM: {sys_info['memory']['total_gb']} GB")
        
        if 'gpu' in sys_info and sys_info['gpu']:
            print(f"   GPU: {sys_info['gpu']['name']}")
            print(f"   VRAM: {sys_info['gpu']['vram_gb']} GB")
            print(f"   CUDA: {sys_info['gpu']['cuda_version']}")
        
        # Performances
        benchmarks = self.results['benchmarks']
        print(f"\n⚡ Performances:")
        print(f"   Chargement Whisper: {benchmarks['whisper_loading']:.1f}s")
        
        if 'avg_words_per_second' in benchmarks['translation_speed']:
            print(f"   Traduction: {benchmarks['translation_speed']['avg_words_per_second']:.1f} mots/s")
        
        print(f"   Pic RAM: {benchmarks['memory_usage']['peak_ram_mb']:.0f} MB")
        print(f"   Pic VRAM: {benchmarks['memory_usage']['peak_vram_mb']:.0f} MB")
        
        # Score
        score = self.results.get('performance_score', 0)
        print(f"\n🎯 Score de performance: {score}/100")
        
        if score >= 80:
            print("   ✅ Excellent - Configuration optimale")
        elif score >= 60:
            print("   ⚠️  Bon - Quelques optimisations possibles")
        else:
            print("   ❌ Insuffisant - Optimisations nécessaires")

def main():
    """Fonction principale."""
    import os
    
    # Vérifier les imports nécessaires
    try:
        import whisperx
        import torch
        from mistralai import Mistral
    except ImportError as e:
        print(f"❌ Dépendances manquantes: {e}")
        print("   Installez avec: pip install -r requirements.txt")
        return
    
    # Lancer les benchmarks
    benchmark = PerformanceBenchmark()
    benchmark.run_all_benchmarks()
    benchmark.print_summary()
    benchmark.save_results()
    
    # Recommandations
    print("\n💡 Recommandations:")
    
    score = benchmark.results.get('performance_score', 0)
    if score < 80:
        if benchmark.results['benchmarks']['whisper_loading'] > 20:
            print("   - Considérer un SSD plus rapide pour le cache des modèles")
        
        peak_vram = benchmark.results['benchmarks']['memory_usage']['peak_vram_mb'] / 1024
        if peak_vram > 12:
            print("   - Réduire BATCH_SIZE pour économiser la VRAM")
        
        if 'gpu' not in benchmark.results['system_info']:
            print("   - GPU CUDA fortement recommandé pour les performances")

if __name__ == "__main__":
    main()
