# services/viral_integration_service.py
"""
VIRAL IMAGE FINDER - ARQV30 Enhanced v3.0
Módulo simplificado para buscar imagens virais sem dependências complexas
"""

import os
import re
import json
import time
import asyncio
import logging
import requests
from typing import List, Dict, Optional, Any
from urllib.parse import urlparse, parse_qs, unquote
from datetime import datetime

# Configuração de logging
logger = logging.getLogger(__name__)

class ViralImageFinder:
    """Classe simplificada para encontrar imagens virais"""
    
    def __init__(self, config: Dict = None):
        """Inicializa o ViralImageFinder"""
        self.config = config or self._load_config()
        
        # Verificar APIs disponíveis
        self.serper_api_key = self.config.get('serper_api_key')
        self.google_search_key = self.config.get('google_search_key')
        self.google_cse_id = self.config.get('google_cse_id')
        
        # Configurar diretórios necessários
        self._ensure_directories()
        
        logger.info("✅ ViralImageFinder (versão simplificada) inicializado")
    
    def _load_config(self) -> Dict:
        """Carrega configurações do ambiente"""
        return {
            'serper_api_key': os.getenv('SERPER_API_KEY'),
            'google_search_key': os.getenv('GOOGLE_SEARCH_KEY'),
            'google_cse_id': os.getenv('GOOGLE_CSE_ID'),
            'max_images': int(os.getenv('MAX_IMAGES', 30)),
            'timeout': int(os.getenv('TIMEOUT', 30)),
            'output_dir': os.getenv('OUTPUT_DIR', 'viral_images_data'),
            'images_dir': os.getenv('IMAGES_DIR', 'downloaded_images'),
        }
    
    def _ensure_directories(self):
        """Garante que todos os diretórios necessários existam"""
        dirs_to_create = [
            self.config['output_dir'],
            self.config['images_dir']
        ]
        
        for directory in dirs_to_create:
            try:
                os.makedirs(directory, exist_ok=True)
                logger.info(f"✅ Diretório criado/verificado: {directory}")
            except Exception as e:
                logger.error(f"❌ Erro ao criar diretório {directory}: {e}")
    
    async def search_images(self, query: str) -> List[Dict]:
        """Busca imagens usando múltiplos provedores com estratégia aprimorada"""
        all_results = []
        
        # Queries mais específicas
        queries = [
            f'"{query}" site:instagram.com',
            f'site:instagram.com/p "{query}"',
            f'"{query}" site:facebook.com',
            f'site:facebook.com/posts "{query}"',
            f'"{query}" site:youtube.com',
            f'site:youtube.com/watch "{query}"',
        ]
        
        for q in queries[:5]:  # Limitar para evitar rate limit
            logger.info(f"🔍 Buscando: {q}")
            
            # Tentar Serper primeiro (mais confiável)
            if self.serper_api_key:
                try:
                    serper_results = await self._search_serper(q)
                    all_results.extend(serper_results)
                    logger.info(f"📊 Serper encontrou {len(serper_results)} resultados para: {q}")
                except Exception as e:
                    logger.error(f"❌ Erro na busca Serper para '{q}': {e}")
            
            # Google CSE como backup
            if len(all_results) < 3 and self.google_search_key and self.google_cse_id:
                try:
                    google_results = await self._search_google_cse(q)
                    all_results.extend(google_results)
                    logger.info(f"📊 Google CSE encontrou {len(google_results)} resultados para: {q}")
                except Exception as e:
                    logger.error(f"❌ Erro na busca Google CSE para '{q}': {e}")
            
            # Rate limiting
            await asyncio.sleep(0.5)
        
        # Remover duplicatas e filtrar URLs válidos
        seen_urls = set()
        unique_results = []
        
        for result in all_results:
            post_url = result.get('page_url', '').strip()
            if post_url and post_url not in seen_urls and self._is_valid_social_url(post_url):
                seen_urls.add(post_url)
                unique_results.append(result)
        
        logger.info(f"🎯 Encontrados {len(unique_results)} posts únicos e válidos")
        return unique_results
    
    def _is_valid_social_url(self, url: str) -> bool:
        """Verifica se é uma URL válida de rede social"""
        if not url or not isinstance(url, str):
            return False
        
        valid_patterns = [
            r'instagram\.com/(p|reel)/',
            r'facebook\.com/.+/posts/',
            r'facebook\.com/.+/photos/',
            r'youtube\.com/watch',
            r'instagram\.com/[^/]+/$'  # Perfis do Instagram
        ]
        
        return any(re.search(pattern, url) for pattern in valid_patterns)
    
    def _is_valid_image_url(self, url: str) -> bool:
        """Verifica se a URL parece ser de uma imagem real"""
        if not url or not isinstance(url, str):
            return False
        
        # URLs que claramente não são imagens
        invalid_patterns = [
            r'instagram\.com/accounts/login',
            r'facebook\.com/login',
            r'login\.php',
            r'/login/',
            r'/auth/',
            r'accounts/login',
            r'\\.html$',
            r'\\.php$',
            r'\\.jsp$',
            r'\\.asp$'
        ]
        
        if any(re.search(pattern, url, re.IGNORECASE) for pattern in invalid_patterns):
            return False
        
        # URLs que provavelmente são imagens
        valid_patterns = [
            r'\\.(jpg|jpeg|png|gif|webp|bmp|svg)(\\?|$)',
            r'scontent.*\\.jpg',
            r'scontent.*\\.png',
            r'cdninstagram\\.com',
            r'fbcdn\\.net',
            r'img\\.youtube\\.com',
            r'i\\.ytimg\\.com',
            r'youtube\\.com.*\\.(jpg|png|webp)',
            r'googleusercontent\\.com',
            r'ggpht\\.com',
            r'ytimg\\.com',
            r'licdn\\.com',
            r'linkedin\\.com.*\\.(jpg|png|webp)',
        ]
        
        return any(re.search(pattern, url, re.IGNORECASE) for pattern in valid_patterns)
    
    async def _search_serper(self, query: str) -> List[Dict]:
        """Busca usando Serper API"""
        if not self.serper_api_key:
            return []
        
        results = []
        search_types = ['images', 'search']  # Busca por imagens e links
        
        for search_type in search_types:
            url = f"https://google.serper.dev/{search_type}"
            payload = {
                "q": query,
                "num": 10,
                "safe": "off",
                "gl": "br",
                "hl": "pt-br"
            }
            
            if search_type == 'images':
                payload.update({
                    "imgSize": "large",
                    "imgType": "photo",
                    "imgColorType": "color",
                    "imgDominantColor": "any"
                })
            
            headers = {
                'X-API-KEY': self.serper_api_key,
                'Content-Type': 'application/json'
            }
            
            try:
                response = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.config['timeout']
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    if search_type == 'images':
                        for item in data.get('images', []):
                            results.append({
                                'image_url': item.get('imageUrl', ''),
                                'page_url': item.get('link', ''),
                                'title': item.get('title', ''),
                                'description': item.get('snippet', ''),
                                'source': 'serper_images'
                            })
                    else:  # search
                        for item in data.get('organic', []):
                            results.append({
                                'image_url': '',  # Será extraída depois
                                'page_url': item.get('link', ''),
                                'title': item.get('title', ''),
                                'description': item.get('snippet', ''),
                                'source': 'serper_search'
                            })
                else:
                    logger.warning(f"⚠️ Serper falhou: {response.status_code}")
                    
            except Exception as e:
                logger.error(f"❌ Erro no Serper: {e}")
            
            # Rate limiting entre tipos de busca
            await asyncio.sleep(0.3)
        
        return results
    
    async def _search_google_cse(self, query: str) -> List[Dict]:
        """Busca usando Google Custom Search"""
        if not self.google_search_key or not self.google_cse_id:
            return []
        
        url = "https://www.googleapis.com/customsearch/v1"
        params = {
            'key': self.google_search_key,
            'cx': self.google_cse_id,
            'q': query,
            'searchType': 'image',
            'num': 10,
            'safe': 'off',
            'fileType': 'jpg,png,jpeg,webp,gif',
            'imgSize': 'large',
            'imgType': 'photo',
            'gl': 'br',
            'hl': 'pt'
        }
        
        try:
            response = requests.get(url, params=params, timeout=self.config['timeout'])
            
            if response.status_code == 200:
                data = response.json()
                results = []
                
                for item in data.get('items', []):
                    results.append({
                        'image_url': item.get('link', ''),
                        'page_url': item.get('image', {}).get('contextLink', ''),
                        'title': item.get('title', ''),
                        'description': item.get('snippet', ''),
                        'source': 'google_cse'
                    })
                
                return results
            else:
                logger.warning(f"⚠️ Google CSE falhou: {response.status_code}")
                
        except Exception as e:
            logger.error(f"❌ Erro no Google CSE: {e}")
        
        return []
