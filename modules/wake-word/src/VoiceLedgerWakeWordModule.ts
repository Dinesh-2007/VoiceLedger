import { NativeModule, requireNativeModule } from 'expo';

declare class VoiceLedgerWakeWordModule extends NativeModule<{}> {}

export default requireNativeModule<VoiceLedgerWakeWordModule>('VoiceLedgerWakeWord');
