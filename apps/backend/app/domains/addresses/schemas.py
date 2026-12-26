from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

AreaCode = Annotated[str, Field(default="", pattern=r"^$|^[0-9]{6}$")]


class AddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    receiver_name: str = Field(min_length=1, max_length=100, description="收件人姓名")
    mobile: str = Field(pattern=r"^\+?[0-9]{6,20}$", description="收件联系电话，可含国际区号")
    province_code: AreaCode = Field(default="", description="省份行政编码，简略地址可为空")
    city_code: AreaCode = Field(default="", description="城市行政编码，简略地址可为空")
    district_code: AreaCode = Field(default="", description="区县行政编码，简略地址可为空")
    province: str = Field(default="", max_length=100, description="省份名称，简略地址可为空")
    city: str = Field(default="", max_length=100, description="城市名称，简略地址可为空")
    district: str = Field(default="", max_length=100, description="区县名称，简略地址可为空")
    street_address: str = Field(min_length=1, max_length=300, description="详细收货地址")
    is_default: bool = Field(default=False, strict=True, description="是否设为默认地址")

    @model_validator(mode="after")
    def validate_region_hierarchy(self) -> AddressInput:
        # 省、市、区编码与名称需成对出现，且保持自上而下的层级完整；允许全部留空或仅填上级区域。
        if bool(self.province_code) != bool(self.province):
            raise ValueError("省份编码与省份名称需同时填写或同时留空")
        if bool(self.city_code) != bool(self.city):
            raise ValueError("城市编码与城市名称需同时填写或同时留空")
        if bool(self.district_code) != bool(self.district):
            raise ValueError("区县编码与区县名称需同时填写或同时留空")
        if self.city_code and not self.province_code:
            raise ValueError("填写城市时必须先选择省份")
        if self.district_code and not self.city_code:
            raise ValueError("填写区县时必须先选择城市")
        return self


class AddressUpdate(AddressInput):
    revision: int = Field(gt=0, description="读取地址时获得的编辑版本")


class AddressRead(AddressInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(description="收货地址 ID")
    revision: int = Field(gt=0, description="当前编辑版本")
