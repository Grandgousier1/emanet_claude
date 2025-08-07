#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script de vérification de l'installation Emanet Subtitles
"""

import sys
import subprocess
from pathlib import Path

def check_python():
    """Vérifie la version Python."""
    print("🐍 Python:", sys.version)
    major, minor = sys.version_info[:2]
    if major < 3 or (major == 3 and minor < 8):
        print("❌ Python 3.8+ requis")
        return False
    print("✅ Version Python OK")
    return True

def check_cuda():
    """Vérifie CUDA et GPU."""
    try:
        import torch
        print(f"\n🎮 PyTorch: {torch.__version__}")
        
        if torch.cuda.is_available():
            print(f"✅ CUDA disponible: {torch.version.cuda}")
            print(f"   GPU: {torch.cuda.get_device_name(0)}")
            vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            print(f"   VRAM: {vram:.1f} GB")
        else:
            print("❌ CUDA non disponible")
            return False
            
    except ImportError:
        print("❌ PyTorch non installé")
        return False
    
    return True

def check_dependencies():
    """Vérifie les dépendances principales."""
    print("\n📦 Vérification des dépendances...")
    
    deps = {
        'whisperx': 'WhisperX',
        'mistralai': 'Mistral AI',
        'tqdm': 'tqdm',
        'yaml': 'PyYAML',
        'dotenv': 'python-dotenv'
    }
    
    all_ok = True
    for module, name in deps.items():
        try:
            __import__(module)
            print(f"✅ {name}")
        except ImportError:
            print(f"❌ {name} manquant")
            all_ok = False
    
    return all_ok

def check_ffmpeg():
    """Vérifie FFmpeg."""
    print("\n🎬 Vérification FFmpeg...")
    try:
        result = subprocess.run(['ffmpeg', '-version'], 
                              capture_output=True, text=True)
        if result.returncode == 0:
            version = result.stdout.split('\n')[0]
            print(f"✅ {version}")
            return True
    except:
        pass
    
    print("❌ FFmpeg non trouvé")
    print("   Installation: sudo apt-get install ffmpeg")
    return False

def check_config():
    """Vérifie la configuration."""
    print("\n⚙️ Vérification configuration...")
    
    # .env
    if Path('.env').exists():
        print("✅ Fichier .env trouvé")
        
        # Vérifier les clés
        try:
            from dotenv import load_dotenv
            import os
            load_dotenv()
            
            if os.getenv('MISTRAL_API_KEY'):
                print("✅ MISTRAL_API_KEY définie")
            else:
                print("❌ MISTRAL_API_KEY manquante")
                
            if os.getenv('HUGGINGFACE_TOKEN'):
                print("✅ HUGGINGFACE_TOKEN défini")
            else:
                print("⚠️ HUGGINGFACE_TOKEN manquant (optionnel)")
                
        except:
            pass
    else:
        print("❌ Fichier .env non trouvé")
        print("   Copiez .env.example vers .env")
    
    # Cookies
    if Path('youtube_cookies.txt').exists():
        size = Path('youtube_cookies.txt').stat().st_size
        print(f"✅ Cookies YouTube trouvés ({size} bytes)")
    else:
        print("⚠️ Cookies YouTube non trouvés (fortement recommandé)")
    
    return True

def check_disk_space():
    """Vérifie l'espace disque."""
    print("\n💾 Espace disque...")
    import shutil
    
    stat = shutil.disk_usage('.')
    free_gb = stat.free / (1024**3)
    total_gb = stat.total / (1024**3)
    
    print(f"   Libre: {free_gb:.1f} GB sur {total_gb:.1f} GB")
    
    if free_gb < 10:
        print("⚠️ Moins de 10 GB libres")
    else:
        print("✅ Espace suffisant")
    
    return True

def main():
    print("="*60)
    print("🔍 VÉRIFICATION DE L'INSTALLATION EMANET SUBTITLES")
    print("="*60)
    
    checks = [
        ("Python", check_python),
        ("CUDA/GPU", check_cuda),
        ("Dépendances", check_dependencies),
        ("FFmpeg", check_ffmpeg),
        ("Configuration", check_config),
        ("Espace disque", check_disk_space)
    ]
    
    results = []
    for name, check_func in checks:
        try:
            results.append(check_func())
        except Exception as e:
            print(f"❌ Erreur lors de la vérification {name}: {e}")
            results.append(False)
    
    print("\n" + "="*60)
    if all(results):
        print("✅ INSTALLATION OK - Prêt à démarrer!")
        print("\nLancez: python emanet_subtitles.py")
    else:
        print("❌ PROBLÈMES DÉTECTÉS - Corrigez les erreurs ci-dessus")
        sys.exit(1)

if __name__ == "__main__":
    main()
