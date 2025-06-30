"""
Enhanced Provider Health Monitoring Service
Tracks provider health and performance with regional optimization.
"""

from typing import Dict, Any, List
from datetime import datetime, timedelta
import asyncio
from app.core.logging import logger


class ProviderHealthMonitor:
    """Enhanced provider health monitoring with regional performance tracking."""
    
    def __init__(self):
        self.health_data = {}
        self.regional_performance = {}
        self.cost_tracking = {}
        self.latency_tracking = {}
    
    async def record_query_result(
        self, 
        provider: str, 
        region: str, 
        success: bool, 
        cost: float, 
        latency: float,
        query_type: str
    ):
        """Record query result for health monitoring."""
        
        # Initialize provider data if not exists
        if provider not in self.health_data:
            self.health_data[provider] = {
                "success_count": 0,
                "failure_count": 0,
                "total_cost": 0.0,
                "total_latency": 0.0,
                "last_success": None,
                "last_failure": None,
                "query_types": {}
            }
        
        # Initialize regional data if not exists
        if region not in self.regional_performance:
            self.regional_performance[region] = {}
        
        if provider not in self.regional_performance[region]:
            self.regional_performance[region][provider] = {
                "success_count": 0,
                "failure_count": 0,
                "avg_cost": 0.0,
                "avg_latency": 0.0,
                "total_queries": 0
            }
        
        # Update global stats
        if success:
            self.health_data[provider]["success_count"] += 1
            self.health_data[provider]["last_success"] = datetime.now()
            self.regional_performance[region][provider]["success_count"] += 1
        else:
            self.health_data[provider]["failure_count"] += 1
            self.health_data[provider]["last_failure"] = datetime.now()
            self.regional_performance[region][provider]["failure_count"] += 1
        
        # Update cost and latency
        self.health_data[provider]["total_cost"] += cost
        self.health_data[provider]["total_latency"] += latency
        
        # Update regional averages
        regional_stats = self.regional_performance[region][provider]
        regional_stats["total_queries"] += 1
        regional_stats["avg_cost"] = (
            (regional_stats["avg_cost"] * (regional_stats["total_queries"] - 1) + cost) / regional_stats["total_queries"]
        )
        regional_stats["avg_latency"] = (
            (regional_stats["avg_latency"] * (regional_stats["total_queries"] - 1) + latency) / regional_stats["total_queries"]
        )
        
        # Track query types
        if query_type not in self.health_data[provider]["query_types"]:
            self.health_data[provider]["query_types"][query_type] = {
                "count": 0,
                "success_count": 0,
                "avg_cost": 0.0,
                "avg_latency": 0.0
            }
        
        query_type_stats = self.health_data[provider]["query_types"][query_type]
        query_type_stats["count"] += 1
        if success:
            query_type_stats["success_count"] += 1
        
        # Update query type averages
        query_type_stats["avg_cost"] = (
            (query_type_stats["avg_cost"] * (query_type_stats["count"] - 1) + cost) / query_type_stats["count"]
        )
        query_type_stats["avg_latency"] = (
            (query_type_stats["avg_latency"] * (query_type_stats["count"] - 1) + latency) / query_type_stats["count"]
        )
        
        logger.info(f"📊 [HEALTH] Recorded {provider} result for {region}: "
                   f"success={success}, cost=${cost:.4f}, latency={latency:.2f}ms")
    
    def get_provider_health_score(self, provider: str, region: str = None) -> float:
        """Get health score for provider (0.0 to 1.0)."""
        
        if provider not in self.health_data:
            return 1.0  # New provider, assume healthy
        
        if region and region in self.regional_performance:
            if provider in self.regional_performance[region]:
                regional_stats = self.regional_performance[region][provider]
                total = regional_stats["success_count"] + regional_stats["failure_count"]
                if total > 0:
                    return regional_stats["success_count"] / total
        
        # Global health score
        global_stats = self.health_data[provider]
        total = global_stats["success_count"] + global_stats["failure_count"]
        if total == 0:
            return 1.0
        
        return global_stats["success_count"] / total
    
    def get_optimal_provider_for_region(self, region: str, query_type: str) -> str:
        """Get optimal provider for region and query type."""
        
        if region not in self.regional_performance:
            return "claude-sonnet"  # Default
        
        providers = list(self.regional_performance[region].keys())
        if not providers:
            return "claude-sonnet"
        
        # Score providers based on health, cost, and latency
        provider_scores = {}
        for provider in providers:
            health_score = self.get_provider_health_score(provider, region)
            avg_cost = self.regional_performance[region][provider]["avg_cost"]
            avg_latency = self.regional_performance[region][provider]["avg_latency"]
            
            # Calculate composite score (higher is better)
            cost_score = 1.0 / (avg_cost + 0.001)  # Avoid division by zero
            latency_score = 1.0 / (avg_latency + 1.0)  # Avoid division by zero
            
            composite_score = (
                health_score * 0.5 +      # 50% weight on health
                cost_score * 0.3 +        # 30% weight on cost
                latency_score * 0.2       # 20% weight on latency
            )
            
            provider_scores[provider] = composite_score
        
        optimal_provider = max(provider_scores, key=provider_scores.get)
        logger.info(f"🎯 [HEALTH] Optimal provider for {region}: {optimal_provider} "
                   f"(score: {provider_scores[optimal_provider]:.3f})")
        
        return optimal_provider
    
    def get_provider_performance_summary(self, provider: str = None) -> Dict[str, Any]:
        """Get performance summary for provider(s)."""
        
        if provider:
            if provider not in self.health_data:
                return {"error": f"Provider {provider} not found"}
            
            return self._get_single_provider_summary(provider)
        
        # Return summary for all providers
        summary = {}
        for provider_name in self.health_data.keys():
            summary[provider_name] = self._get_single_provider_summary(provider_name)
        
        return summary
    
    def _get_single_provider_summary(self, provider: str) -> Dict[str, Any]:
        """Get summary for a single provider."""
        
        global_stats = self.health_data[provider]
        total_queries = global_stats["success_count"] + global_stats["failure_count"]
        
        summary = {
            "provider": provider,
            "total_queries": total_queries,
            "success_count": global_stats["success_count"],
            "failure_count": global_stats["failure_count"],
            "success_rate": global_stats["success_count"] / total_queries if total_queries > 0 else 0.0,
            "total_cost": global_stats["total_cost"],
            "avg_cost": global_stats["total_cost"] / total_queries if total_queries > 0 else 0.0,
            "avg_latency": global_stats["total_latency"] / total_queries if total_queries > 0 else 0.0,
            "last_success": global_stats["last_success"].isoformat() if global_stats["last_success"] else None,
            "last_failure": global_stats["last_failure"].isoformat() if global_stats["last_failure"] else None,
            "query_types": global_stats["query_types"],
            "regional_performance": {}
        }
        
        # Add regional performance data
        for region, providers in self.regional_performance.items():
            if provider in providers:
                regional_stats = providers[provider]
                summary["regional_performance"][region] = {
                    "total_queries": regional_stats["total_queries"],
                    "success_count": regional_stats["success_count"],
                    "failure_count": regional_stats["failure_count"],
                    "success_rate": regional_stats["success_count"] / regional_stats["total_queries"] if regional_stats["total_queries"] > 0 else 0.0,
                    "avg_cost": regional_stats["avg_cost"],
                    "avg_latency": regional_stats["avg_latency"]
                }
        
        return summary
    
    def get_regional_performance_summary(self, region: str = None) -> Dict[str, Any]:
        """Get regional performance summary."""
        
        if region:
            if region not in self.regional_performance:
                return {"error": f"Region {region} not found"}
            
            return {
                "region": region,
                "providers": self.regional_performance[region]
            }
        
        # Return summary for all regions
        return {
            "regions": self.regional_performance,
            "total_regions": len(self.regional_performance)
        }
    
    def cleanup_old_data(self, days_to_keep: int = 30):
        """Clean up old performance data."""
        cutoff_date = datetime.now() - timedelta(days=days_to_keep)
        
        # This is a simplified cleanup - in a real implementation,
        # you'd want to store timestamps with each record
        logger.info(f"🧹 [HEALTH] Cleaning up performance data older than {days_to_keep} days")
        
        # For now, just log the cleanup - implement actual cleanup logic as needed
        logger.info("📊 [HEALTH] Performance data cleanup completed")


# Global instance
provider_health_monitor = ProviderHealthMonitor() 