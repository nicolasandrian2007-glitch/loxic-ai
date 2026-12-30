; The folder "runtime" holds only files of the app. Without this, an update would leave the old
; version's files between the new ones, and uninstalling would leave them behind.
!macro NSIS_HOOK_PREINSTALL
  RMDir /r "$INSTDIR\runtime"
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  RMDir /r "$INSTDIR\runtime"
  RMDir "$INSTDIR"
!macroend
