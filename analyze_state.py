#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Analyseur d'état pour Emanet Subtitles
Affiche des statistiques détaillées sur le traitement
"""

import json
import sys
from pathlib import Path
from datetime import datetime
from collections import Counter

def load_state(state_file='processing_state.json'):
    """Charge le fichier d'état."""
    path = Path(state_file)
    if not path.exists():
        print(f"❌ Fichier d'état non trouvé: {state_file}")
        sys.exit(1)
    
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def format_duration(seconds):
    """Formate une durée en heures:minutes:secondes."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"

def analyze_state(state):
    """Analyse l'état et affiche les statistiques."""
    print("="*60)
    print("📊 ANALYSE DE L'ÉTAT DE TRAITEMENT")
    print("="*60)
    
    # Informations générales
    print("\n📅 Informations générales:")
    print(f"   Créé le: {state.get('created_at', 'N/A')}")
    print(f"   Dernière mise à jour: {state.get('updated_at', 'N/A')}")
    print(f"   Playlist: {state.get('playlist_url', 'N/A')}")
    
    # Statistiques globales
    stats = state.get('statistics', {})
    print("\n📈 Statistiques globales:")
    print(f"   Total vidéos: {stats.get('total', 0)}")
    print(f"   ✅ Complétées: {stats.get('completed', 0)}")
    print(f"   ❌ Échouées: {stats.get('failed', 0)}")
    print(f"   ⏭️  Ignorées: {stats.get('skipped', 0)}")
    
    # Analyse détaillée
    videos = state.get('videos', {})
    if not videos:
        print("\n⚠️ Aucune vidéo traitée")
        return
    
    # Comptage par statut
    status_count = Counter(v.get('status', 'unknown') for v in videos.values())
    print("\n📊 Répartition par statut:")
    for status, count in status_count.most_common():
        percentage = (count / len(videos)) * 100
        print(f"   {status}: {count} ({percentage:.1f}%)")
    
    # Vidéos en cours
    in_progress = [vid for vid, data in videos.items() 
                   if data.get('status') not in ['completed', 'failed', 'skipped']]
    if in_progress:
        print(f"\n⏳ Vidéos en cours ({len(in_progress)}):")
        for vid in in_progress[:5]:  # Limite à 5
            data = videos[vid]
            print(f"   - {data.get('title', vid)[:50]}... ({data.get('status', 'unknown')})")
        if len(in_progress) > 5:
            print(f"   ... et {len(in_progress) - 5} autres")
    
    # Vidéos échouées
    failed = [(vid, data) for vid, data in videos.items() 
              if data.get('status') == 'failed']
    if failed:
        print(f"\n❌ Vidéos échouées ({len(failed)}):")
        for vid, data in failed[:5]:
            error = data.get('error', 'Erreur inconnue')
            print(f"   - {data.get('title', vid)[:40]}...")
            print(f"     Erreur: {error[:60]}...")
        if len(failed) > 5:
            print(f"   ... et {len(failed) - 5} autres")
    
    # Statistiques de taille
    completed = [data for data in videos.values() 
                 if data.get('status') == 'completed']
    if completed:
        total_audio_mb = sum(d.get('audio_size_mb', 0) for d in completed)
        total_srt_kb = sum(d.get('srt_size_kb', 0) for d in completed)
        total_segments = sum(d.get('segments_count', 0) for d in completed)
        
        print(f"\n💾 Statistiques de taille (vidéos complétées):")
        print(f"   Audio total téléchargé: {total_audio_mb:.1f} MB")
        print(f"   SRT total généré: {total_srt_kb:.1f} KB")
        print(f"   Segments transcrits: {total_segments}")
        if completed:
            print(f"   Moyenne segments/vidéo: {total_segments/len(completed):.0f}")
    
    # Estimation du temps
    if completed:
        # Calcul du temps moyen par vidéo (basé sur les timestamps)
        durations = []
        for data in completed:
            if 'created_at' in data and 'completed_at' in data:
                try:
                    start = datetime.fromisoformat(data['created_at'])
                    end = datetime.fromisoformat(data['completed_at'])
                    duration = (end - start).total_seconds()
                    durations.append(duration)
                except:
                    pass
        
        if durations:
            avg_duration = sum(durations) / len(durations)
            remaining = stats.get('total', 0) - stats.get('completed', 0)
            
            print(f"\n⏱️  Estimations temporelles:")
            print(f"   Temps moyen/vidéo: {format_duration(avg_duration)}")
            if remaining > 0:
                estimated_remaining = remaining * avg_duration
                print(f"   Temps restant estimé: {format_duration(estimated_remaining)}")
    
    # Recommandations
    print("\n💡 Recommandations:")
    
    if failed:
        print("   - Des vidéos ont échoué, vérifiez les logs")
    
    if status_count.get('downloading', 0) > 0:
        print("   - Téléchargements en cours, vérifiez la connexion")
    
    completion_rate = stats.get('completed', 0) / max(stats.get('total', 1), 1) * 100
    if completion_rate < 50:
        print(f"   - Taux de complétion faible ({completion_rate:.1f}%)")
        print("     Vérifiez les cookies YouTube et les clés API")

def main():
    """Fonction principale."""
    if len(sys.argv) > 1:
        state_file = sys.argv[1]
    else:
        state_file = 'processing_state.json'
    
    try:
        state = load_state(state_file)
        analyze_state(state)
    except Exception as e:
        print(f"❌ Erreur: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
