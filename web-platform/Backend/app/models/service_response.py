"""
Pydantic schemas for service API responses.
Stores all external service API call results in a unified collection.
"""
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, Literal
from datetime import datetime


class ServiceResponseBase(BaseModel):
    """Base schema for service responses"""
    user_id: str = Field(..., description="User ID who triggered the service call")
    service_name: str = Field(..., description="Name of the service (e.g., 'cv_parsing', 'assistant')")
    service_version: Optional[str] = Field(None, description="Version of the service")
    service_endpoint: str = Field(..., description="Full endpoint URL that was called")


class ServiceResponseCreate(ServiceResponseBase):
    """Schema for creating a new service response record"""
    request_data: Dict[str, Any] = Field(..., description="Request data sent to service")
    response_data: Optional[Dict[str, Any]] = Field(None, description="Response data from service")
    status: Literal["success", "error", "pending"] = Field(default="pending")
    error_message: Optional[str] = Field(None, description="Error message if status is error")


class ServiceResponseUpdate(BaseModel):
    """Schema for updating a service response record"""
    response_data: Optional[Dict[str, Any]] = None
    status: Optional[Literal["success", "error", "pending"]] = None
    error_message: Optional[str] = None


class ServiceResponse(ServiceResponseBase):
    """Schema for service response with MongoDB fields"""
    id: str = Field(..., alias="_id", description="MongoDB document ID")
    request_data: Dict[str, Any]
    response_data: Optional[Dict[str, Any]] = None
    status: Literal["success", "error", "pending"]
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        populate_by_name = True
        from_attributes = True
