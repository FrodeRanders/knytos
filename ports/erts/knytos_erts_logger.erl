%% SPDX-License-Identifier: Apache-2.0
%% Synchronous native logger handler; acceptance supplies no persistence receipt.
-module(knytos_erts_logger).
-export([adding_handler/1, changing_config/3, log/2]).

%% Explicit native formatting avoids legacy error_logger defaults, terminal
%% timestamps and regex newline folding. The I/O adapter frames newlines.
formatter() -> {logger_formatter,#{template => [level,": ",msg,"\n"],
                                 depth => 20,single_line => false,time_offset => 0}}.

adding_handler(Config) -> {ok,Config#{formatter => formatter()}}.

changing_config(_, _, New) ->
    Native = formatter(),
    case maps:get(formatter,New,Native) of
        Native -> {ok,New#{formatter => Native}};
        _ -> {error,enotsup}
    end.

log(#{level := Level}=Event, #{formatter := {logger_formatter,Format}}) ->
    Device = case Level of
        emergency -> stderr;
        alert -> stderr;
        critical -> stderr;
        error -> stderr;
        _ -> stdout
    end,
    Text = logger_formatter:format(Event,Format),
    case knytos_erts_io:write(Device,unicode:characters_to_binary(Text),unicode) of
        ok -> ok;
        Error -> erlang:error({native_log_write,Error})
    end.
