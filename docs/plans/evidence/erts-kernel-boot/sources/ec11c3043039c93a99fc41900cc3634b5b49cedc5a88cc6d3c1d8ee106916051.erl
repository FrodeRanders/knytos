%% SPDX-License-Identifier: Apache-2.0
%% Synchronous native logger handler; acceptance supplies no persistence receipt.
-module(knytos_erts_logger).
-export([adding_handler/1, log/2]).

adding_handler(Config) -> {ok,Config}.

log(#{level := Level}=Event, _) ->
    Device = case Level of
        emergency -> stderr;
        alert -> stderr;
        critical -> stderr;
        error -> stderr;
        _ -> stdout
    end,
    Text = logger_formatter:format(Event,#{template => [level,": ",msg,"\n"]}),
    knytos_erts_io:write(Device,unicode:characters_to_binary(Text),unicode).
