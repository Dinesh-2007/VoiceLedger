import { registerWebModule, NativeModule } from 'expo';

// VoiceLedgerWakeWordModule is not available on the web platform.
class VoiceLedgerWakeWordModule extends NativeModule<{}> {}

export default registerWebModule(VoiceLedgerWakeWordModule, 'VoiceLedgerWakeWordModule');
