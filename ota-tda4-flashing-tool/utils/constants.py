# constants.py
# EXACT mapping of VFlashAutomationTypes.h

from enum import IntEnum


# ==================================================
# VFLASH STATUS (FlashStatus)
# ==================================================
class VFlashStatus(IntEnum):
    FS_Success = 0                          # Reprogramming successful
    FS_Running = 2
    FS_LicenseIsNotAvailable = 9 
    FS_Initialstate = -1           # vFlash License is not available

    # Errors – call GetLastFlashError(...)
    FS_Aborted = 10                         # Flash aborted by user
    FS_UnknownError = 11                    # Unknown error occurred
    FS_ProcessingFlashwareFailed = 15
    FS_InitializingCommunicationFailed = 16
    FS_StopReprogrammingFailed = 17
    FS_ProjectDataInvalid = 18
    FS_InitializingFlashLibraryFailed = 19
    FS_ScriptVersionMismatch = 20
    FS_LoadingProjectFailed = 21
    FS_FlashwareChanged = 22
    FS_ReadingExpectedIdentsFailed = 23
    FS_ForceBootModeFailed = 24
    FS_SwitchBaudrateFailed = 25
    FS_SendWakeUpPatternFailed = 26

    FS_GeneralScriptFailure = 40
    FS_SeedKeyHandlingFailed = 41
    FS_SecurityAccessFailed = 42
    FS_CommunicationFailed = 43
    FS_DiagnosticTransactionFailed = 44
    FS_SoftwareIntegrityCheckFailed = 45
    FS_NegativeResponseReceived = 46
    FS_EraseMemoryFailed = 47
    FS_SoftwareAuthenticityCheckFailed = 48
    FS_SoftwareCompatibilityCheckFailed = 49
    FS_FingerprintCheckFailed = 50
    FS_HardwareCompatibilityCheckFailed = 51
    FS_ProgrammingPreconditionsCheckFailed = 52
    FS_InvalidParameterDetected = 53

    FS_GeneralCustomActionFailure = 60
    FS_CustomActionAttributeConversionFailed = 61

    FS_ReportingFailure = 80


# ==================================================
# VFLASH RESULT (FlashResult)
# ==================================================
class VFlashResult(IntEnum):
    FR_Success = 0
    FR_Initialstate = -1

    FR_InitializationError = 10
    FR_DeinitializationError = 11
    FR_InvalidProjectHandle = 12
    FR_InvalidLicense = 13

    FR_StopFailed = 20
    FR_ProjectInProcessing = 21

    FR_NoProjectLoaded = 30
    FR_ProjectPathInvalid = 31
    FR_InconsistentProject = 32
    FR_InvalidCallbacks = 33
    FR_ProcessingFlashwareError = 34
    FR_ChannelAlreadyInUse = 35
    FR_NetworkActivationFailed = 36
    FR_ChannelInvalid = 37
    FR_NoCanDriverAvailable = 40

    FR_InvalidCommandOrder = 50
    FR_FileNotFound = 51
    FR_ProjectLoadFailed = 52
    FR_ProjectUnloadFailed = 53
    FR_MaxProjectNumberExceeded = 54

    FR_AttributeNotFound = 55
    FR_AttributeConversionFailed = 56

    FR_TemplateNotFound = 57
    FR_TemplatePropertyNotFound = 58

    FR_DatablockNotFound = 59
    FR_DatablockPropertyNotFound = 60

    FR_InvalidUseCase = 70
    FR_InvalidComParam = 71
    FR_InvalidBusType = 72

    FR_UnknownError = 100


# ==================================================
# REPORTING OPTIONS (BIT FLAGS)
# ==================================================
class VFlashReportOptions(IntEnum):
    RO_Default = 0
    RO_DisableFlashScriptReporting = 1       # (1 << 0)
    RO_DisableCustomActionReporting = 2      # (1 << 1)
    RO_DenyOverwritingReportPathInScript = 4 # (1 << 2)
    RO_AppendToExistingReport = 8             # (1 << 3)

# if __name__ == "__main__":
#     init_result_value = 9
#     if init_result_value == VFlashStatus.FS_Success:
#         print("vFlash initialized successfully.")
#     else:
#         try:
#             # Convert the raw integer back into the Enum member
#             status = VFlashStatus(init_result_value)
#             print(f"Failed: {status.name} (Error Code: {init_result_value})")
#         except ValueError:
#             # This handles cases where the DLL returns a code not defined in your Enum
#             print(f"Failed: Unknown Error (Error Code: {init_result_value})")